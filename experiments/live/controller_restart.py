"""Offline Controller restart worker over Codex JSON-RPC fixtures and an existing task store."""

import argparse
from contextlib import closing
from dataclasses import dataclass, replace
import fcntl
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from continuum.capture import capture_workspace, verify_workspace
from continuum.codex_adapter import (
    FixtureAuthority, GoalState, MAX_REPLY_BYTES, continuation_candidate, read_request,
    limit_failure_fixture, reactive_quota_fixture, reactive_reset_hint_fixture, read_thread_fixture,
    quota_fixture, resume_request, resumed_settings_fixture, settings_digest, started_turn_fixture,
    _constant, _parse, _unique,
)
from continuum.handoff import NATIVE_SIGNAL, native_continuation
from continuum.lease import LaunchReceipt, LeaseCoordinator
from continuum.lifecycle import Action, ContractError, State
from continuum.portability import CriterionEvidence, fingerprint
from continuum.quota_observer import AccountReadGrant, ShadowObserver
from continuum.reconciliation import HostObservation, HostState, RecoveryResult, history_digest
from continuum.scheduler import PullScheduler
from continuum.simulation import FakeProvider, SimulationController
from continuum.store import OfflineTaskStore
from continuum.systemd_wake import SystemdWake, unit_id
from experiments.live.execution_control_trial import (
    TrialError, digest, durable_new, encoded, settings, test_profile_hashes,
    verify_initial_scope, workspace_identity,
)

PROVIDER = FakeProvider('fake:codex')
CRITERIA = ('files-exact', 'final-reply')
REACTIVE_CHECKPOINT = 'reactive-fixture-observe-and-resume'
CANARY_CHECKPOINT = 'canary-fixture-requires-operator-grant'


def require(condition, reason):
    if not condition:
        raise ContractError(reason)


def workspace_fingerprint(workspace):
    return digest(encoded([str(workspace), workspace_identity(workspace)]))


def config_fingerprint(response, workspace, profile):
    binding = settings(response, test_profile_hashes(profile), workspace)
    verify_initial_scope(binding)
    return digest(encoded(binding))


def history_ref(task, thread):
    turns = thread.get('turns')
    require(isinstance(turns, list) and bool(turns) and all(type(turn) is dict for turn in turns),
            'fixture-history-missing')
    ids = [turn.get('id') for turn in turns]
    require(all(isinstance(turn_id, str) and turn_id for turn_id in ids)
            and len(set(ids)) == len(ids), 'fixture-history-turn-identity')
    items = turns[0].get('items')
    require(type(items) is list and all(type(item) is dict for item in items), 'fixture-history-items-invalid')
    messages = [item.get('content') for item in items if item.get('type') == 'userMessage']
    require(len(messages) == 1 and type(messages[0]) is list
            and all(type(part) is dict for part in messages[0]), 'fixture-history-request-missing')
    messages = [part.get('text') for part in messages[0]]
    require(len(messages) == 1 and isinstance(messages[0], str)
            and digest(messages[0].encode()) == task.contract.request_digest,
            'fixture-history-request-mismatch')
    return 'codex-fixture-history:' + digest(encoded(turns))


def paused_history(task, thread):
    ref = history_ref(task, thread)
    require(thread['turns'][-1].get('status') == 'interrupted'
            and all(turn.get('status') in ('interrupted', 'completed') for turn in thread['turns']),
            'fixture-history-not-paused')
    return ref


def turn_receipt(task, turn_id):
    return digest(encoded([task.binding.session_id, turn_id]))


def launch_record(store, task):
    for row in reversed(store.history(task.contract.task_id, task.contract.generation)):
        entry = json.loads(row['payload'])
        event = entry.get('event', {})
        if event.get('action') == Action.LAUNCHED.value and event['attempt'] == task.attempt:
            return entry
    raise ContractError('fixture-launch-receipt-missing')


def capture_pause(store, task, episode, read_reply, workspace, allowed_paths, now, *, due_at,
                  limit_notifications=None, limit_quota=None, canary_only=False):
    PROVIDER.check_binding(task.binding)
    require(not task.contract.authorization_ref.startswith('advisory-canary:') or canary_only,
            'advisory-canary-checkpoint-required')
    require(task.binding.workspace_id == workspace_fingerprint(workspace), 'workspace-identity-mismatch')
    thread = read_thread_fixture(task.binding, read_reply)
    progress = 'verified-fixture-progress'
    next_action = 'resume-injected-fixture'
    if limit_notifications is None:
        require(limit_quota is None and not canary_only, 'quota fixture requires a verified limit')
        native_ref = paused_history(task, thread)
    else:
        native_ref = history_ref(task, thread)
        require(task.checkpoint_ref is None and allowed_paths == ('a.txt',),
                'reactive-fixture-requires-first-local-checkpoint')
        limit_failure_fixture(limit_notifications, task.binding, thread)
        require(reactive_reset_hint_fixture(limit_quota, task.binding.account_ref, now) == due_at,
                'reactive-fixture-wake-mismatches-reset-hint')
        progress = 'verified-limit:' + digest(encoded([digest(limit_notifications), digest(limit_quota)]))
        next_action = CANARY_CHECKPOINT if canary_only else REACTIVE_CHECKPOINT
        require(thread['status']['type'] == 'idle', 'reactive-fixture-thread-not-idle')
    if task.checkpoint_ref is not None:
        previous = store.capture_evidence(task.contract.task_id, task.contract.generation)
        turns = thread['turns']
        require(history_ref(task, dict(thread, turns=turns[:-1])) == previous.native_history_ref,
                'fixture-prior-history-digest-mismatch')
        current = turn_receipt(task, turns[-1]['id'])
        require(launch_record(store, task)['event']['evidence_ref'] == 'reconciled:' + current,
                'fixture-paused-turn-lacks-launch-receipt')
    else:
        require(len(thread['turns']) == 1, 'fixture-initial-pause-ambiguous')
    return episode.capture(
        SimulationController(store), PROVIDER, task, now, root=workspace, allowed_paths=allowed_paths,
        due_at=due_at, native_history_ref=native_ref, progress_ref=progress,
        next_action_ref=next_action,
        criteria=tuple(CriterionEvidence(c, 'unknown')
        for c in task.contract.criteria), data_classes=('code',), explicitly_authorized=True,
    )


@dataclass(frozen=True)
class FixtureResumeConsent:
    """Consent sealed into the request grant before the first simulated execution."""

    task_id: str
    generation: int
    request_digest: str
    scope_digest: str
    workspace_id: str
    account_ref: str
    config_fingerprint: str
    expires_at: int
    max_turns: int
    confirmed: bool

    @property
    def ref(self):
        return 'advisory-canary:' + fingerprint(self)

    def verify(self, task, now):
        contract, binding = task.contract, task.binding
        require(self.confirmed is True and type(self.max_turns) is int and self.max_turns == 1
                and type(self.expires_at) is int and now < self.expires_at <= contract.expires_at,
                'advisory-canary-initial-consent-expired-or-invalid')
        require(self.ref == contract.authorization_ref == binding.authority_ref
                and (self.task_id, self.generation, self.request_digest, self.scope_digest, self.workspace_id,
                     self.account_ref, self.config_fingerprint) ==
                (contract.task_id, contract.generation, contract.request_digest, contract.scope_digest,
                 contract.workspace_id, binding.account_ref, binding.config_fingerprint),
                'advisory-canary-initial-consent-mismatch')


@dataclass(frozen=True)
class FixtureCanaryGrant:
    """One explicit grant for the file-only trial. No live verifier consumes it."""

    wake_id: str
    binding_digest: str
    failed_turn_id: str
    approved_at: int
    expires_at: int
    confirmed: bool
    initial_consent: FixtureResumeConsent | None = None

    def verify(self, task, ticket, now):
        require(self.confirmed is True and type(self.approved_at) is int and type(self.expires_at) is int,
                'canary-grant-not-confirmed')
        require(0 <= self.approved_at <= now < self.expires_at <= task.contract.expires_at
                and self.expires_at - self.approved_at <= 120, 'canary-grant-expired-or-invalid')
        require(self.wake_id == unit_id(ticket) and self.binding_digest == fingerprint(task.binding),
                'canary-grant-scope-mismatch')
        require(now > ticket.due_at, 'canary-reset-hint-not-elapsed')
        if self.initial_consent is not None:
            require(type(self.initial_consent) is FixtureResumeConsent,
                    'advisory-canary-initial-consent-required')
            self.initial_consent.verify(task, now)
            require(self.expires_at <= self.initial_consent.expires_at,
                    'advisory-canary-expiry-exceeds-initial-consent')
        else:
            require(not task.contract.authorization_ref.startswith('advisory-canary:'),
                    'advisory-canary-initial-consent-required')


def verify_advisory_canary_read(receipt, task, ticket, account, at):
    read = receipt.get('advisoryRead')
    require(type(read) is dict and read.get('confirmed') is True
            and read.get('wake') == unit_id(ticket) and read.get('checkpoint') == ticket.checkpoint_digest
            and read.get('authGeneration') == task.binding.authority_fingerprint,
            'advisory-canary-separate-read-approval-required')
    issued, expires = read.get('approvedAt'), read.get('expiresAt')
    require(type(issued) is int and type(expires) is int and ticket.due_at <= issued <= at < expires
            and expires <= ticket.expires_at, 'advisory-canary-read-window-invalid')
    auth = {'account_receipt': read.get('accountReceipt'), 'auth_generation': read['authGeneration']}
    with TemporaryDirectory(prefix='continuum-advisory-canary-fixture-') as scratch:
        shadow = Path(scratch) / 'shadow.db'
        with closing(ShadowObserver(shadow)) as observer:
            scope = observer.advisory_scope(**auth)
            require(scope is not None, 'advisory-canary-authenticated-account-unverified')
            quota_scope, authority = scope
            grant = AccountReadGrant(quota_scope.account_ref, authority, issued, expires, True)
            read_ticket = observer.claim_advisory(grant, issued, **auth)
            require(read_ticket is not None and observer.ingest_advisory(read_ticket, grant, account, at, **auth),
                    'advisory-canary-account-scope-mismatch')
        with closing(ShadowObserver(shadow)) as observer:
            view = observer.view(at)
        require(view.get('account_verified') is True and view['local_received_at'] == at
                and view['eligible_to_resume'] is None
                and view['ordinary_usage_allowed'] is not False, 'advisory-canary-read-not-usable')


def verify_canary_read(packet, task, ticket, grant, now):
    receipt = _parse(packet, 6)
    at = receipt.get('localReceiptAt')
    require(type(at) is int and at == now and ticket.due_at < at
            and grant.approved_at <= at < grant.expires_at, 'canary-read-not-fresh')
    raw = encoded(receipt.get('reply'))
    observation = quota_fixture(raw, at)
    account = _parse(raw, 5)
    require(account.get('accountId') == task.binding.account_ref, 'canary-quota-account-unverified')
    require(observation['ordinary_usage_allowed'] is not False
            and all(window['remaining'] > 0 for window in observation['windows'])
            and not {'provider-limit-reached-reported', 'spend-control-reached'} & set(observation['issues']),
            'canary-quota-denied')
    permission = account.get('ordinaryUsageAllowed')
    require((permission is None or permission is True)
            and observation['windows']
            and not {'invalid-bucket', 'invalid-window', 'bucket-id-mismatch', 'legacy-alias-unresolved'}
                    & set(observation['issues']), 'canary-quota-unverified')
    if grant.initial_consent is not None:
        verify_advisory_canary_read(receipt, task, ticket, account, at)


class FixtureAppServer:
    """File-only wire simulation. No attached native session or network capability."""

    def __init__(self, directory):
        self.directory = directory

    def _read(self, name):
        path = self.directory / name
        require(path.is_file() and not path.is_symlink(), 'missing-fixture-response')
        with path.open('rb') as stream:
            return stream.read(MAX_REPLY_BYTES + 1)

    def read_thread(self, request):
        require(request['method'] == 'thread/read' and request['params']['includeTurns'],
                'full exact history must be requested')
        return self._read('read.json')

    def reopen_thread(self, request):
        require(request['method'] == 'thread/resume' and set(request['params']) == {'threadId', 'excludeTurns'},
                'fixture-resume-must-have-no-overrides')
        return self._read('resume.json')

    def read_quota(self):
        return self._read('quota.json')

    def read_canary_quota(self):
        return self._read('canary-quota.json')

    def dispatch(self, request, lease):
        require(request['method'] == 'turn/start' and lease.command_digest is not None,
                'no-issued-fixture-dispatch')
        durable_new(self.directory / f'sent-{lease.command_digest}.json', encoded(request))
        return self._read('start.json')


def observe(task, evidence, now, state, receipt, *, launch=None):
    return HostObservation(fingerprint(task), fingerprint(task.binding), history_digest(evidence),
                           now, state, True, True, receipt, launch)


def resume_fixture(store, task, ticket, now, workspace, profile, server, *, reactive=False, canary=None):
    evidence = store.capture_evidence(ticket.task_id, ticket.generation)
    if (evidence.next_action_ref == CANARY_CHECKPOINT) != (canary is not None):
        return RecoveryResult(task, 'canary-grant-required-for-this-checkpoint')
    coordinator = LeaseCoordinator(store)
    # The Controller lock spans this check and claim. Do not reclaim a canary
    # opportunity after process loss even if the previous read lease expired.
    if canary is not None and coordinator.current(ticket.task_id, ticket.generation) is not None:
        return RecoveryResult(task, 'canary-lease-already-claimed')
    lease = coordinator.claim(ticket, now)
    if lease is None:
        return RecoveryResult(task, 'lease-unavailable')
    observer = SimulationController(store)
    try:
        require(task.binding.workspace_id == workspace_fingerprint(workspace), 'workspace-identity-mismatch')
        verify_workspace(evidence, workspace, explicitly_authorized=True)
        require((evidence.next_action_ref in (REACTIVE_CHECKPOINT, CANARY_CHECKPOINT)) == reactive,
                'reactive-checkpoint-requires-scheduled-admission')
        if canary is not None:
            canary.verify(task, ticket, now)
        elif reactive:
            require(reactive_quota_fixture(server.read_quota(), task.binding.account_ref, now),
                    'reactive-fixture-quota-denied-or-unverified')
        continuation = native_continuation(task, evidence, now)
        read = server.read_thread(read_request(task.binding, continuation, include_turns=True))
        prior_thread = read_thread_fixture(task.binding, read)
        recovered_history = history_ref(task, prior_thread) if reactive else paused_history(task, prior_thread)
        require(recovered_history == evidence.native_history_ref, 'native-history-digest-mismatch')
        if canary is not None:
            terminal = prior_thread['turns'][-1]
            require(prior_thread['status']['type'] == 'idle' and terminal['id'] == canary.failed_turn_id
                    and terminal['status'] == 'failed'
                    and terminal['error'].get('codexErrorInfo') == 'usageLimitExceeded'
                    and evidence.progress_ref.startswith('verified-limit:'), 'canary-terminal-turn-mismatch')
        resumed = server.reopen_thread(resume_request(task.binding, continuation))
        metadata = resumed_settings_fixture(task.binding, resumed)
        if reactive:
            require(history_ref(task, metadata['thread']) == evidence.native_history_ref,
                    'reactive-resume-history-mismatch')
        require(config_fingerprint(metadata, workspace, profile) == task.binding.config_fingerprint,
                'configuration-binding-mismatch')
        binding = task.binding
        authority = FixtureAuthority(
            fingerprint(continuation), digest(read), digest(resumed), binding.account_ref,
            binding.authority_fingerprint, binding.config_fingerprint, binding.workspace_id,
            settings_digest(metadata), True, True, GoalState.ABSENT,
        )
        wire_turn = continuation_candidate(binding, continuation, read, resumed, authority)
        if canary is not None:
            verify_canary_read(server.read_canary_quota(), task, ticket, canary, now)
    except (ContractError, TrialError, OSError) as exc:
        blocked = observer.stop(task, now, action=Action.BLOCK)
        reason = str(exc) if not isinstance(exc, OSError) else 'fixture-preflight-io-error'
        return RecoveryResult(blocked, reason, Action.BLOCK)

    # Only the injected offline test gate feeds this legacy synthetic readiness input.
    waiting = observe(task, evidence, now, HostState.IDLE, digest(resumed))
    issued = coordinator.issue(lease, now, observation=waiting, root=workspace,
                               explicitly_authorized=True, quota_ready=True)
    if issued.candidate is None:
        return RecoveryResult(issued.task, issued.reason)
    active_lease = coordinator.current(ticket.task_id, ticket.generation)
    require(active_lease is not None and active_lease.command_digest == fingerprint(issued.candidate)
            and issued.candidate.continuation == continuation, 'issued-fixture-command-mismatch')
    reply = None
    try:
        reply = server.dispatch(wire_turn, active_lease)
        turn_id = started_turn_fixture(reply)
        require(turn_id not in {turn['id'] for turn in prior_thread['turns']},
                'fixture-start-steered-prior-turn')
    except (ContractError, OSError):
        reconciled = coordinator.resolve(active_lease, now)
        if canary is not None:
            reason = 'canary-provider-rejected' if canary_rejected(reply) else 'canary-receipt-uncertain'
            return replace(reconciled, reason=reason)
        return reconciled

    launched = observe(issued.task, evidence, now, HostState.ACTIVE, digest(reply),
                       launch=turn_receipt(issued.task, turn_id))
    receipt = LaunchReceipt(active_lease.command_digest, launched)
    return coordinator.resolve(active_lease, now, receipt=receipt, root=workspace, explicitly_authorized=True)


def canary_rejected(reply):
    if reply is None or len(reply) > MAX_REPLY_BYTES:
        return False
    try:
        message = json.loads(reply, object_pairs_hook=_unique, parse_constant=_constant)
    except (ValueError, RecursionError):
        return False
    error = message.get('error') if type(message) is dict else None
    data = error.get('data') if type(error) is dict else None
    return (type(data) is dict and data.get('codexErrorInfo') == 'usageLimitExceeded'
            and type(error.get('code')) is int and type(error.get('message')) is str
            and set(message) == {'id', 'error'} and type(message['id']) is int and message['id'] == 3)


def recover_once(database, task_id, generation, now, workspace, profile, server, *,
                 expected_ticket=None, scheduled=None, canary=None):
    require(type(server) is FixtureAppServer, 'only the file-only Codex fixture is permitted')
    require(canary is None or (type(canary) is FixtureCanaryGrant and scheduled is not None),
            'canary-requires-explicit-fixture-grant-and-scheduled-wake')
    # The kernel lock covers the commit/send gap. SQLite still fences the durable ticket and lease.
    fd = os.open(database, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return RecoveryResult(None, 'controller-already-active')
        with closing(OfflineTaskStore(database, existing_only=True)) as store:
            task = store.get(task_id, generation)
            require(task.binding is not None, 'missing-fixture-binding')
            PROVIDER.check_binding(task.binding)
            due = PullScheduler(store).snapshot(now).due if task.state == State.WAITING else ()
            ticket = next((item for item in due if (item.task_id, item.generation) == (task_id, generation)), None)
            if expected_ticket is not None and ticket != expected_ticket:
                return RecoveryResult(task, 'stale-wake')
            if scheduled is not None and task.state != State.RESUMING:
                identifier, projected, current = scheduled
                require(now == current.now, 'fixture-callback-clock-mismatch')
                delivered, reason = SystemdWake(store).due_ticket(identifier, projected, current)
                if delivered is None or delivered != ticket:
                    return RecoveryResult(task, reason or 'stale-wake')
            if ticket is not None:
                return resume_fixture(store, task, ticket, now, workspace, profile, server,
                                      reactive=scheduled is not None, canary=canary)
            if task.state == State.RESUMING:
                lease = LeaseCoordinator(store).current(task_id, generation)
                if lease is not None:
                    if scheduled is not None and unit_id(lease.ticket) != scheduled[0]:
                        return RecoveryResult(task, 'stale-wake')
                    return LeaseCoordinator(store).resolve(lease, now)
            if task.state in (State.RUNNING, State.DRAINING):
                return RecoveryResult(task, 'no-checkpointed-recovery-for-active-task')
            return RecoveryResult(task, 'no-due-fixture-work')
    finally:
        os.close(fd)


def finish_fixture(store, task, workspace, *, read_reply, start_reply, now):
    PROVIDER.check_binding(task.binding)
    require(task.contract.criteria == CRITERIA, 'unsupported-fixture-criteria')
    require(task.binding.workspace_id == workspace_fingerprint(workspace), 'workspace-identity-mismatch')
    started_turn = started_turn_fixture(start_reply)
    launch = launch_record(store, task)
    require(launch['event']['evidence_ref'] == 'reconciled:' + turn_receipt(task, started_turn)
            and launch['host_observation']['receipt_digest'] == digest(start_reply),
            'no-matching-launch-receipt')
    thread = read_thread_fixture(task.binding, read_reply)
    require(thread['status']['type'] == 'idle', 'fixture-completion-thread-not-idle')
    history_ref(task, thread)
    evidence = store.capture_evidence(task.contract.task_id, task.contract.generation)
    final = thread['turns'][-1]
    require(history_ref(task, dict(thread, turns=thread['turns'][:-1])) == evidence.native_history_ref
            and final.get('id') == started_turn
            and final.get('status') == 'completed', 'fixture-completion-history-mismatch')
    require(any(item.get('type') == 'userMessage' and item.get('content') == [
        {'type': 'text', 'text': NATIVE_SIGNAL},
    ] for item in final.get('items', [])), 'fixture-completion-request-changed')
    replies = [item.get('text') for item in final['items'] if item.get('type') == 'agentMessage']
    require(replies and replies[-1] == 'DONE', 'fixture-final-reply-mismatch')
    after = capture_workspace(workspace, ('a.txt', 'b.txt'), explicitly_authorized=True)
    first, second = after.artifacts
    require(replace(after, artifacts=(first,)) == evidence.manifest
            and first.worktree_digest == digest(b'A\n')
            and second.worktree_digest == digest(b'B\n'), 'fixture-artifact-oracle-mismatch')
    return SimulationController(store).complete(PROVIDER, task, now, passed_criteria=CRITERIA)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('database', 'workspace', 'profile', 'transcript'):
        parser.add_argument(arg, type=Path)
    parser.add_argument('task_id')
    parser.add_argument('generation', type=int)
    parser.add_argument('now', type=int)
    args = parser.parse_args()
    try:
        result = recover_once(args.database, args.task_id, args.generation, args.now,
                              args.workspace, args.profile, FixtureAppServer(args.transcript))
    except (ContractError, TrialError, OSError):
        print(json.dumps({'state': None, 'reason': 'offline-recovery-refused'}))
        return 2
    print(json.dumps({'state': result.task.state.value if result.task else None, 'reason': result.reason}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
