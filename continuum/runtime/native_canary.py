"""Single-use execution lane for an independently approved Experimental Canary."""

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys

from continuum.codec import canonical
from continuum.lifecycle import Action, ContractError, State
from continuum.portability import fingerprint
from continuum.quota_observer import ShadowObserver
from continuum.store import OfflineTaskStore
from .protocol import authority_ref
from .protocol import digest, encoded, server_command, settings, verify_profile_unchanged
from .experimental_runtime import change, key, owner, run_owned, timestamp
from .native_live_continuity import SOURCE, matches_account, sealed_runtime, verify_runtime
from .native_observation import record_observation, verified_limit_checkpoint, bound_event, require_contract, advisory_verdict
from .native_workspace import NativeRun, owned_server, verify_native_config, verify_verification

# No CLI, systemd service or settings file enables this lane. The release gate
# can open only after separate authorization for an authenticated Canary.
LIVE_CANARY_ENABLED = False
AUTOMATIC_HANDOFF_ENABLED = False
MAX_LOCAL_ADVISORY_AGE = 60
GRANT_KIND = 'experimental-canary'


def _approval_scope(store, task, record, revision, seconds, expires_at, *, valid_after_read=None):
    require_contract(type(revision) is int and 0 < revision <= task.revision, 'canary-booked-revision-required')
    row = store.journal_record(task, revision)
    booking = json.loads(row['payload'])
    event, read = booking.get('event', {}), booking.get('read_grant', {})
    wake = event.get('wake_ref')
    continuity = record.get('continuity', {})
    require_contract(event.get('action') == Action.OBSERVE_AT.value and read.get('live_advisory') is True
             and wake == 'observe:' + digest(canonical(read).encode()) and read['checkpoint'] == task.checkpoint_digest
             and read['binding'] == fingerprint(task.binding) and read['request'] == task.contract.scope_digest
             and continuity.get('mode') == 'experimental-observation' and continuity['canary_turns'] == 1
             and continuity['quota_reads'] == 1 and task.contract.max_attempts - task.attempt == 1,
             'canary-booked-checkpoint-or-turn-unverified')
    sealed_runtime(task, record, Path(read['shadow']))
    if valid_after_read is not None:
        require_contract(expires_at is None and type(valid_after_read) is int and 0 < valid_after_read <= 8 * 86400,
                         'canary-approval-expiry-invalid')
        expires_at = booking['due_at'] + valid_after_read
    require_contract(type(seconds) is int and 5 < seconds <= record['budget_seconds']
             and type(expires_at) is int and booking['due_at'] < expires_at <= task.contract.expires_at,
             'canary-approval-budget-or-expiry-invalid')
    return {'task': key(task)[0], 'generation': key(task)[1], 'booked_revision': revision,
            'booked_snapshot': row['state_digest'], 'checkpoint': task.checkpoint_digest,
            'binding': read['binding'], 'request_scope': read['request'],
            'thread': task.binding.session_id, 'denied_turn': record['denied_turn'], 'wake': wake, 'booked_at': event['at'],
            'read_due_at': booking['due_at'], 'read_expires_at': read['expires_at'], 'reset_hint': read['reset_hint'],
            'turns': 1, 'seconds': seconds, 'expires_at': expires_at}


def _grants(store, task):
    return store.experimental_grants(task, GRANT_KIND)


def operator_approval(store, task, *, revision, seconds, expires_at, confirmation, valid_after_read=None):
    """Preview or record local consent for the currently booked read Wake. No provider I/O."""
    with store.transaction(write=confirmation is not None):
        current = store.task_in_transaction(*key(task))
        revision = current.revision if revision is None else revision
        require_contract(current == task and current.revision == revision and current.wake_ref is not None,
                 'canary-booking-changed')
        record = verified_limit_checkpoint(store, current)
        scope = _approval_scope(store, current, record, revision, seconds, expires_at,
                                valid_after_read=valid_after_read)
        now = timestamp()
        require_contract(scope['wake'] == current.wake_ref and current.updated_at <= now < scope['read_due_at']
                 and not _grants(store, current)
                 and not store.has_task_lease(current),
                 'canary-approval-requires-an-unclaimed-future-wake')
        approval = digest(canonical(scope).encode())
        if confirmation is not None:
            require_contract(confirmation == approval, 'separate-canary-confirmation-required')
            grant = f"live-canary:{approval}:{revision}:{seconds}:{scope['expires_at']}:{now}"
            store.record_experimental_grant(current, GRANT_KIND, grant)
        return {'state': 'approved' if confirmation is not None else 'preview',
                'approval': approval, 'live_execution_enabled': LIVE_CANARY_ENABLED, **scope}


def _approved_scope(store, task, record, now):
    grants = _grants(store, task)
    require_contract(len(grants) == 1, 'separate-canary-confirmation-required')
    parsed = re.fullmatch(r'live-canary:([a-f0-9]{64}):(\d{1,19}):(\d{1,3}):(\d{1,19}):(\d{1,19})', grants[0])
    require_contract(parsed is not None, 'canary-approval-corrupt')
    approval, revision, budget, expires_at, issued_at = parsed.groups()
    scope = _approval_scope(store, task, record, int(revision), int(budget), int(expires_at))
    require_contract(approval == digest(canonical(scope).encode()) and scope['booked_at'] <= int(issued_at) < scope['read_due_at']
             and int(issued_at) <= now < scope['expires_at'], 'canary-approval-expired-or-changed')
    return approval, scope


def _fresh_advisory(task, root, pin, receipt, scope, now):
    require_contract(now < min(scope['expires_at'], scope['read_expires_at'], task.contract.expires_at),
             'canary-authorization-window-closed')
    with closing(ShadowObserver(root / 'advisory.db')) as observer:
        sample = observer.snapshot(now)
        require_contract(matches_account(sample, pin) and sample.received_at is not None
                 and scope['read_due_at'] <= sample.received_at <= receipt['event']['at'] <= now
                 and receipt['reset_hint'] < sample.received_at
                 and now - sample.received_at <= MAX_LOCAL_ADVISORY_AGE
                 and fingerprint(sample) == receipt['read_fingerprint']
                 and advisory_verdict(observer.view(now), verified=True) == 'advisory-observed',
                 'canary-advisory-denied-stale-or-unverified')


def _eligible(store, expected, now):
    task = store.task_in_transaction(*key(expected))
    require_contract(task == expected and task.wake_ref is None and task.attempt < task.contract.max_attempts
             and now < task.contract.expires_at, 'canary-authorization-revoked-or-exhausted')
    record = verified_limit_checkpoint(store, task)
    approval, scope = _approved_scope(store, task, record, now)
    rows = store.journal_entries(task)
    revision = scope['booked_revision']
    require_contract(task.revision == revision + 2, 'canary-approved-wake-transition-required')
    retired, receipt = (json.loads(row['payload']) for row in rows[revision + 1:])
    require_contract(retired['event']['action'] == Action.RETIRE_OBSERVATION.value
             and retired['event']['evidence_ref'] == 'live-advisory-read-consumed'
             and receipt['event']['action'] == Action.AUDIT_CONTINUITY.value
             and receipt['event']['evidence_ref'] == 'live-continuity:advisory-observed'
             and receipt.get('wake') == scope['wake'] and receipt.get('checkpoint') == scope['checkpoint']
             and receipt.get('read_expires_at') == scope['read_expires_at']
             and receipt.get('reset_hint') == scope['reset_hint'],
             'canary-live-advisory-required')
    require_contract(not store.has_task_lease(task),
             'canary-read-lease-still-active')
    shadow = Path(record['session_root']) / 'advisory.db'
    pin, root = sealed_runtime(task, record, shadow)
    _fresh_advisory(task, root, pin, receipt, scope, now)
    return record, pin, root, approval, scope, receipt


def _reserve(store, expected, now):
    with store.transaction():
        _, _, _, approval, scope, receipt = _eligible(store, expected, now)
        event = bound_event(expected, Action.CANARY_TURN, now, evidence_ref='live-canary:' + approval)
        reserved = store.apply_experimental_event(expected, event)
        return reserved, scope, receipt


class CanaryRun(NativeRun):
    opening_account = False

    def remaining(self):
        require_contract(timestamp() < self.expiry, 'canary-task-expired')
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
    require_contract(thread.get('id') == run.thread_id and thread.get('ephemeral') is False
             and thread.get('status', {}).get('type') in allowed
             and type(thread.get('turns')) is list and len(thread['turns']) == run.task.attempt
             and capture.native_history_ref == 'codex-history:' + digest(encoded([thread['id'], thread['turns']])),
             'canary-thread-or-history-changed')
    last = thread['turns'][-1]
    require_contract(last['id'] == denied_turn and last['status'] == 'failed'
             and (last.get('error') or {}).get('codexErrorInfo') == 'usageLimitExceeded',
             'canary-original-limit-turn-unverified')
    run.verified_turns = [(turn['id'], digest(encoded(turn))) for turn in thread['turns']]


async def _execute(run, expected, record, pin, binary, auth):
    verify_verification(run.workspace, run.options, deadline=run.deadline)
    root, profile = run.root, pin['profile']
    require_contract(re.fullmatch(r'verification-[a-z0-9_]{8}', pin['scratch']) is not None,
             'canary-verifier-path-unverified')
    run.scratch = root / pin['scratch']
    run.scratch.mkdir(mode=0o700)
    try:
        return await _resume(run, expected, record, pin, binary, auth, profile)
    finally:
        shutil.rmtree(run.scratch)


async def _resume(run, expected, record, pin, binary, auth, profile):
    store, root = run.store, run.root
    command, environment, config = server_command(binary, root, auth)
    capture = store.capture_evidence(*key(expected))
    run.opening_account = True
    async with owned_server(command, environment, run) as server:
        with closing(ShadowObserver(root / 'advisory.db')) as observer:
            identity = observer.advisory_scope(server.account_receipt, pin['credential'])
            require_contract(identity is not None
                     and (identity[0].account_ref, identity[1]) == (pin['account'], pin['authority']),
                     'canary-account-changed')
        run.opening_account = False
        before = await verify_native_config(server, run, binary)
        read = await server.ask('thread/read', {'threadId': run.thread_id, 'includeTurns': True})
        _recover_history(run, read['thread'], capture, record['denied_turn'], resumed=False)
        restored = await server.ask('thread/resume', {'threadId': run.thread_id})
        _recover_history(run, restored['thread'], capture, record['denied_turn'], resumed=True)
        require_contract(digest(encoded(settings(restored, profile, run.workspace))) == expected.binding.config_fingerprint
                 and before == await verify_native_config(server, run, binary)
                 and authority_ref(auth) == expected.binding.account_ref, 'canary-effective-settings-changed')
        verify_profile_unchanged(config.parent, profile)
        require_contract(run.snapshot(capture.manifest) == capture.manifest, 'canary-workspace-changed-before-turn')
        run.remaining()
        run.task, scope, receipt = _reserve(store, expected, timestamp())

        def recheck_runtime():
            verify_profile_unchanged(config.parent, profile)
            verify_verification(run.workspace, run.options, deadline=run.deadline)
            require_contract(authority_ref(auth) == expected.binding.account_ref and authority_ref(Path(binary)) ==
                     pin['binary_identity'], 'canary-runtime-changed-before-send')
            _fresh_advisory(expected, root, pin, receipt, scope, timestamp())

        outcome, history = await run.run_turn(server, reserved=recheck_runtime)
        current = run.commit_terminal()
        manifest = run.snapshot(capture.manifest)
        require_contract(outcome in ('completed', 'interrupted', 'usage-limit'), 'canary-terminal-unverified')
        if current.state != State.DRAINING and outcome == 'completed':
            require_contract(await run.test_completion(server, manifest) is None, 'canary-completion-unmet')
        require_contract(before == await verify_native_config(server, run, binary), 'canary-effective-settings-changed')
        await server.quiet(seconds=0.2)
    verify_profile_unchanged(config.parent, profile)
    require_contract(run.measurements().get('server_process_group_empty') is True
             and authority_ref(auth) == expected.binding.account_ref and run.snapshot(manifest, after_exit=True) == manifest,
             'canary-cleanup-or-workspace-unverified')
    current = store.get(*key(expected))
    if current.state == State.DRAINING:
        return run.park(current, history, paths=tuple(row.path for row in manifest.artifacts),
                        progress='native-manifest:' + fingerprint(manifest), canceled=True, manifest=manifest)
    require_contract(outcome == 'completed', 'canary-provider-rejected-or-unverified')
    run.remaining()
    return change(store, current, Action.COMPLETE, verified_criteria=run.criteria,
                  evidence_ref='native-manifest:' + fingerprint(manifest))


def _queue_worker(database, task_id, generation, booked_revision):
    unit = 'continuum-canary-' + digest(canonical([str(database), task_id, generation, booked_revision]).encode())
    subprocess.run(
        ['systemd-run', '--user', '--no-block', '--quiet', '--collect', '--expand-environment=no',
         '--unit=' + unit, '--property=Type=exec', '--property=RuntimeMaxSec=305s',
         '--property=TimeoutStopSec=5s', '--property=KillMode=control-group',
         '--property=WorkingDirectory=' + str(SOURCE), '/usr/bin/env', '-i', 'PATH=' + os.defpath, 'LANG=C',
         str(Path(sys.executable).absolute()), '-m', 'continuum.runtime.native_canary',
         '--db', str(database), '--task', task_id, '--generation', str(generation),
         '--booked-revision', str(booked_revision)],
        check=True, timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def handoff_approved(database, task_id, generation, booked_revision):
    """Project a fresh observation into a separate worker after the read store closes."""
    if not (AUTOMATIC_HANDOFF_ENABLED and LIVE_CANARY_ENABLED):
        return False
    expected = None
    try:
        with closing(OfflineTaskStore(database, existing_only=True)) as store, store.transaction(write=False):
            task = store.task_in_transaction(task_id, generation)
            if task.revision != booked_revision + 2:
                return False
            _, _, _, _, _, receipt = _eligible(store, task, timestamp())
            if receipt.get('reset_observed') is not True:
                return False
            expected = task
        _queue_worker(database, task_id, generation, booked_revision)
    except (ContractError, OSError, ValueError, KeyError, TypeError, sqlite3.Error,
            subprocess.SubprocessError, RuntimeError):
        if expected is not None:
            # If enqueue failed ambiguously, an untouched candidate is closed to
            # further sends. A worker that already reserved owns its own outcome.
            with closing(OfflineTaskStore(database, existing_only=True)) as store, store.transaction():
                if store.task_in_transaction(task_id, generation) == expected:
                    record_observation(store, expected, timestamp(), 'canary-worker-handoff-unverified', live=True)
        return False
    return True


def execute_approved(database, task_id, generation, booked_revision):
    """Reopen the exact handoff. The identifier conveys no execution authority."""
    require_contract(LIVE_CANARY_ENABLED, 'live-experimental-canary-disabled')
    with closing(OfflineTaskStore(database, existing_only=True)) as store, owner(database) as free:
        require_contract(free, 'another-experimental-controller-active')
        task = store.get(task_id, generation)
        require_contract(type(booked_revision) is int and booked_revision > 0 and task.revision == booked_revision + 2,
                 'canary-handoff-revision-mismatch')
        with store.transaction(write=False):
            record, pin, root, _, scope, _ = _eligible(store, task, timestamp())
        now = timestamp()
        budget = min(scope['seconds'], scope['expires_at'] - now, task.contract.expires_at - now)
        require_contract(budget > 5, 'canary-runtime-budget-exhausted')
        run = CanaryRun(store, record | {'budget_seconds': budget}, root, expiry=now + budget)
        run.task, run.thread_id = task, task.binding.session_id

        async def start(run, _task_id, _binary, _auth):
            binary, auth = verify_runtime(pin, root)
            return await _execute(run, task, record, pin, binary, auth)

        result = run_owned(run, task_id, None, None, start)
        if 'failure' in result and store.get(*key(task)) == task:
            from .experimental_runtime import operator_status
            blocked = change(store, task, Action.BLOCK, evidence_ref='live-canary-preflight-unverified')
            return result | operator_status(store, blocked)
        return result


def main(argv=None):
    """Private worker boundary for a previously booked Advisory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True, type=Path)
    parser.add_argument('--task', required=True)
    parser.add_argument('--generation', required=True, type=int)
    parser.add_argument('--booked-revision', required=True, type=int)
    args = parser.parse_args(argv)
    if not LIVE_CANARY_ENABLED:
        state = 'disabled'
    else:
        try:
            result = execute_approved(args.db, args.task, args.generation, args.booked_revision)
            state = result['state']
        except (ContractError, OSError, sqlite3.Error, ValueError, KeyError, TypeError):
            state = 'blocked'
    print(json.dumps({'state': state}))
    return int(state != 'completed')


if __name__ == '__main__':
    raise SystemExit(main())
