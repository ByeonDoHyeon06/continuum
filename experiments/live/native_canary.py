"""Single-use execution lane for an independently approved Experimental Canary."""

from contextlib import closing
from dataclasses import asdict
import json
from pathlib import Path
import re
import shutil

from continuum.codec import canonical
from continuum.lifecycle import Action, State, reduce
from continuum.portability import fingerprint
from continuum.quota_observer import ShadowObserver
from continuum.store import OfflineTaskStore, _hash
from experiments.live.controller_restart_live import authority_ref
from experiments.live.execution_control_trial import digest, encoded, server_command, settings, verify_profile_unchanged
from experiments.live.experimental_runtime import change, key, owner, run_owned, timestamp
from experiments.live.native_live_continuity import _matched, _runtime, _verify_runtime
from experiments.live.native_observation import _checkpoint, _event, _require, advisory_verdict
from experiments.live.native_workspace import NativeRun, owned_server, verify_native_config

# No CLI, systemd service or settings file enables this lane. The release gate
# can open only after separate authorization for an authenticated Canary.
LIVE_CANARY_ENABLED = False
MAX_LOCAL_ADVISORY_AGE = 60


def _eligible(store, expected, now):
    task = store._load(key(expected))
    _require(task == expected and task.wake_ref is None and task.attempt < task.contract.max_attempts
             and now < task.contract.expires_at, 'canary-authorization-revoked-or-exhausted')
    record = _checkpoint(store, task)
    _require(record['continuity'].get('canary_turns') == 1, 'canary-not-approved-at-task-start')
    row = store._row('SELECT payload,payload_digest FROM journal WHERE task_id=? AND generation=? AND revision=?',
                     (*key(task), task.revision))
    _require(row and _hash(row['payload']) == row['payload_digest'], 'canary-advisory-receipt-corrupt')
    receipt = json.loads(row['payload'])
    _require(receipt['event']['evidence_ref'] == 'live-continuity:advisory-observed'
             and receipt.get('checkpoint') == task.checkpoint_digest
             and receipt['reset_hint'] < now < receipt['read_expires_at']
             and record['continuity']['quota_reads'] == 1, 'canary-live-advisory-required')
    _require(not store._row("SELECT 1 FROM journal WHERE task_id=? AND generation=? "
                           "AND json_extract(payload, '$.event.action')=?", (*key(task), Action.CANARY_TURN.value)),
             'canary-already-consumed')
    _require(not store._row('SELECT 1 FROM leases WHERE task_id=? AND generation=?', key(task)),
             'canary-read-lease-still-active')
    shadow = Path(record['session_root']) / 'advisory.db'
    pin, root = _runtime(task, record, shadow)
    with closing(ShadowObserver(shadow)) as observer:
        sample = observer._load(now)
        _require(_matched(sample, pin) and sample.received_at is not None
                 and receipt['reset_hint'] < sample.received_at <= now
                 and now - sample.received_at <= MAX_LOCAL_ADVISORY_AGE
                 and fingerprint(sample) == receipt['read_fingerprint']
                 and advisory_verdict(observer.view(now), verified=True) == 'advisory-observed',
                 'canary-advisory-denied-stale-or-unverified')
    return record, pin, root


def _reserve(store, expected, now, confirmation):
    with store._transaction():
        _eligible(store, expected, now)
        _require(confirmation == fingerprint(expected), 'separate-canary-confirmation-required')
        event = _event(expected, Action.CANARY_TURN, now, evidence_ref='live-canary:' + confirmation)
        return store._commit(expected, reduce(expected, event), 'event',
                             canonical({'event': asdict(event), 'due_at': None}))


class CanaryRun(NativeRun):
    opening_account = False

    def remaining(self):
        _require(timestamp() < self.expiry, 'canary-task-expired')
        return super().remaining()

    def observe(self, method, params):
        if method == 'account/updated' and params.get('reason') == 'workspaceRoutingReady' and self.opening_account:
            return
        super().observe(method, params)

    def turn_prompt(self):
        return (self.options['request'] + '\n\nContinue only the unfinished portion in this same checkout. '
                'Reuse completed work from this Thread. Keep the original completion conditions and approved scope.')


def _recover_history(run, thread, capture, denied_turn, *, resumed):
    allowed = ('idle',) if resumed else ('idle', 'notLoaded')
    _require(thread.get('id') == run.thread_id and thread.get('ephemeral') is False
             and thread.get('status', {}).get('type') in allowed
             and type(thread.get('turns')) is list and len(thread['turns']) == run.task.attempt
             and capture.native_history_ref == 'codex-history:' + digest(encoded([thread['id'], thread['turns']])),
             'canary-thread-or-history-changed')
    last = thread['turns'][-1]
    _require(last['id'] == denied_turn and last['status'] == 'failed'
             and (last.get('error') or {}).get('codexErrorInfo') == 'usageLimitExceeded',
             'canary-original-limit-turn-unverified')
    run.verified_turns = [(turn['id'], digest(encoded(turn))) for turn in thread['turns']]


async def _execute(run, expected, record, pin, binary, auth, confirmation):
    root, profile = run.root, pin['profile']
    _require(re.fullmatch(r'verification-[a-z0-9_]{8}', pin['scratch']) is not None,
             'canary-verifier-path-unverified')
    run.scratch = root / pin['scratch']
    run.scratch.mkdir(mode=0o700)
    try:
        return await _resume(run, expected, record, pin, binary, auth, profile, confirmation)
    finally:
        shutil.rmtree(run.scratch)


async def _resume(run, expected, record, pin, binary, auth, profile, confirmation):
    store, root = run.store, run.root
    command, environment, config = server_command(binary, root, auth)
    capture = store.capture_evidence(*key(expected))
    run.opening_account = True
    async with owned_server(command, environment, run) as server:
        with closing(ShadowObserver(root / 'advisory.db')) as observer:
            identity = observer.advisory_scope(server.account_receipt, pin['credential'])
            _require(identity is not None
                     and (identity[0].account_ref, identity[1]) == (pin['account'], pin['authority']),
                     'canary-account-changed')
        run.opening_account = False
        before = await verify_native_config(server, run, binary)
        read = await server.ask('thread/read', {'threadId': run.thread_id, 'includeTurns': True})
        _recover_history(run, read['thread'], capture, record['denied_turn'], resumed=False)
        restored = await server.ask('thread/resume', {'threadId': run.thread_id})
        _recover_history(run, restored['thread'], capture, record['denied_turn'], resumed=True)
        _require(digest(encoded(settings(restored, profile, run.workspace))) == expected.binding.config_fingerprint
                 and before == await verify_native_config(server, run, binary)
                 and authority_ref(auth) == expected.binding.account_ref, 'canary-effective-settings-changed')
        verify_profile_unchanged(config.parent, profile)
        _require(run.snapshot(capture.manifest) == capture.manifest, 'canary-workspace-changed-before-turn')
        run.remaining()
        run.task = _reserve(store, expected, timestamp(), confirmation)
        def recheck_runtime():
            verify_profile_unchanged(config.parent, profile)
            _require(authority_ref(auth) == expected.binding.account_ref and authority_ref(Path(binary)) ==
                     pin['binary_identity'], 'canary-runtime-changed-before-send')

        outcome, history = await run.run_turn(server, reserved=recheck_runtime)
        current = run.commit_terminal()
        manifest = run.snapshot(capture.manifest)
        _require(outcome in ('completed', 'interrupted', 'usage-limit'), 'canary-terminal-unverified')
        if current.state != State.DRAINING and outcome == 'completed':
            _require(await run.test_completion(server, manifest) is None, 'canary-completion-unmet')
        _require(before == await verify_native_config(server, run, binary), 'canary-effective-settings-changed')
        await server.quiet(seconds=0.2)
    verify_profile_unchanged(config.parent, profile)
    _require(run.measurements().get('server_process_group_empty') is True
             and authority_ref(auth) == expected.binding.account_ref and run.snapshot(manifest, after_exit=True) == manifest,
             'canary-cleanup-or-workspace-unverified')
    current = store.get(*key(expected))
    if current.state == State.DRAINING:
        return run.park(current, history, paths=tuple(row.path for row in manifest.artifacts),
                        progress='native-manifest:' + fingerprint(manifest), canceled=True, manifest=manifest)
    _require(outcome == 'completed', 'canary-provider-rejected-or-unverified')
    run.remaining()
    return change(store, current, Action.COMPLETE, verified_criteria=run.criteria,
                  evidence_ref='native-manifest:' + fingerprint(manifest))


def execute_approved(database, task_id, generation, confirmation):
    """Internal entry point. A live Advisory callback has no access to this lane."""
    _require(LIVE_CANARY_ENABLED, 'live-experimental-canary-disabled')
    with closing(OfflineTaskStore(database, existing_only=True)) as store, owner(database) as free:
        _require(free, 'another-experimental-controller-active')
        task = store.get(task_id, generation)
        _require(confirmation == fingerprint(task), 'separate-canary-confirmation-required')
        with store._transaction(write=False):
            record, pin, root = _eligible(store, task, timestamp())
        now = timestamp()
        budget = min(record['budget_seconds'], task.contract.expires_at - now)
        _require(budget > 5, 'canary-runtime-budget-exhausted')
        run = CanaryRun(store, record | {'budget_seconds': budget}, root, expiry=now + budget)
        run.task, run.thread_id = task, task.binding.session_id

        async def start(run, _task_id, _binary, _auth):
            binary, auth = _verify_runtime(pin, root)
            return await _execute(run, task, record, pin, binary, auth, confirmation)

        result = run_owned(run, task_id, None, None, start)
        if 'failure' in result and store.get(*key(task)) == task:
            from experiments.live.experimental_runtime import operator_status
            blocked = change(store, task, Action.BLOCK, evidence_ref='live-canary-preflight-unverified')
            return result | operator_status(store, blocked)
        return result
