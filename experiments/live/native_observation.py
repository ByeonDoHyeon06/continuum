"""Offline-only Native Runtime handoff to the existing Shadow/systemd read path."""

import argparse
from contextlib import closing
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys

from continuum.capture import _path, verify_workspace
from continuum.codec import canonical
from continuum.codex_adapter import MAX_REPLY_BYTES, _parse, _unique, started_turn_fixture
from continuum.lifecycle import Action, ContractError, Event, State, is_experimental, reduce
from continuum.portability import fingerprint
from continuum.quota_observer import AccountReadGrant, DENIAL_ISSUES, DURATIONS, ShadowObserver, UNRESOLVED_DENIAL
from continuum.store import OfflineTaskStore, _hash
from continuum.systemd_wake import ClockStamp, SystemdWake
from experiments.live.execution_control_trial import TrialError
from experiments.live.controller_restart import canary_rejected
from experiments.live.experimental_runtime import key, request_record
from experiments.live.native_verification import completed_unittest

RECENT_SECONDS = 300
RESET_DELAY_SECONDS = 60
RESET_EXPIRY_SECONDS = 360
TIMER_REGISTRATION_FAILED = 'live-advisory-timer-registration-failed'
INVALID_WINDOWS = {'bucket-id-mismatch', 'legacy-alias-unresolved', 'invalid-window', 'invalid-bucket'}


@dataclass(frozen=True)
class FixtureScope:
    """Independent offline fixture attestation. No live transport can mint this witness."""

    provider_account: str
    credential_ref: str
    model: str
    thread: str
    periods: tuple[int, ...]


@dataclass(frozen=True)
class ReadApproval:
    task_digest: str
    scope_digest: str
    expires_at: int
    confirmed: bool


@dataclass(frozen=True)
class AdvisoryFixtureScope:
    account_receipt: dict
    auth_generation: str
    credential_ref: str
    config_fingerprint: str


def scope_digest(scope):
    return 'fixture:' + fingerprint(scope)


def _require(condition, reason):
    if not condition:
        raise ContractError(reason)


def _event(task, action, now, **fields):
    return Event(*key(task), task.revision, task.attempt, action, now, task.binding.binding_id,
                 task.ownership_epoch, binding=task.binding, **fields)


def _checkpoint(store, task):
    _require(is_experimental(task) and task.state == State.WAITING and task.checkpoint_ref,
             'native-task-not-parked')
    record = request_record(store, task)
    _require(record.get('mode') == 'native-workspace', 'observation-requires-native-workspace')
    capture = store._capture(task, store._checkpoint(task))
    _require(capture.next_action_ref == 'manual-recovery-only'
             and capture.progress_ref.startswith('native-manifest:'), 'native-checkpoint-not-verified')
    drain = store._row('SELECT payload,payload_digest FROM journal WHERE task_id=? AND generation=? AND revision=?',
                       (*key(task), capture.source.revision))
    prior = store._row('SELECT payload,payload_digest FROM journal WHERE task_id=? AND generation=? AND revision=?',
                       (*key(task), capture.source.revision - 1))
    _require(drain and prior and all(_hash(r['payload']) == r['payload_digest'] for r in (drain, prior)),
             'native-terminal-evidence-missing')
    denied = json.loads(drain['payload'])['event']
    ended = json.loads(prior['payload'])['event']
    digest = capture.native_history_ref.removeprefix('codex-history:')
    _require(denied['action'] == Action.DRAIN.value and denied['evidence_ref'] == 'terminal-usage-limit:' + digest
             and ended['action'] == Action.TURN_ENDED.value and ended['evidence_ref'].startswith('native-turn:'),
             'native-terminal-usage-limit-required')
    verify_workspace(capture, Path(record['workspace']), explicitly_authorized=True, reject_ignored=True)
    return record | {'denied_turn': ended['evidence_ref'].removeprefix('native-turn:')}


def _covered(state, scope):
    periods = tuple(sorted(window.duration_minutes for window in state.windows))
    return (bool(periods) and periods == scope.periods and len(set(periods)) == len(periods)
            and set(periods) <= DURATIONS and len({window.meter for window in state.windows}) == 1)


def _matched_shadow(task, record, observer, scope, now):
    state = observer._load(now)
    _require(type(scope) is FixtureScope and scope.credential_ref == task.binding.account_ref
             and scope.thread == task.binding.session_id and scope.model == record['model'],
             'native-account-or-observation-scope-unverified')
    _require((state.scope, state.session_ref) == observer._scope(scope.provider_account, scope.model, scope.thread),
             'native-shadow-scope-mismatch')
    _require(_covered(state, scope), 'native-shadow-window-coverage-unverified')
    return state


def _reset_hint(state, now):
    if (state.received_at is None or not 0 <= now - state.received_at <= RECENT_SECONDS
            or state.permission is not False or state.ticket is not None or INVALID_WINDOWS.intersection(state.issues)):
        return None
    full = [w.reset_hint_at for w in state.windows if w.used_percent == 100]
    return max(full) if full and all(hint is not None and hint > now for hint in full) else None


class NativeObservation:
    """A narrow binding of the existing task checkpoint, observation Wake and Shadow database."""

    def __init__(self, shadow, scope, approval, stamp):
        self.shadow = Path(shadow).absolute()
        self.scope = scope
        self.approval = approval
        self.stamp = stamp

    def schedule(self, store, parked):
        grant = self.approval
        _require(type(grant) is ReadApproval and grant.confirmed is True and grant.task_digest == fingerprint(parked),
                 'explicit-native-read-approval-required')
        _require(type(self.scope) is FixtureScope and grant.scope_digest == scope_digest(self.scope),
                 'native-account-or-observation-scope-unverified')
        return self._schedule(store, parked)

    def _prepare(self, task, record, observer, now):
        _require('continuity' not in record, 'integrated-advisory-needs-its-own-approval')
        return _matched_shadow(task, record, observer, self.scope, now)

    def _deadline(self, task, reset):
        return self.approval.expires_at

    def _hint(self, state, now):
        return _reset_hint(state, now)

    def _grant_fields(self, task, reset):
        return {'scope': scope_digest(self.scope)}

    def _schedule(self, store, parked):
        now = self.stamp.now
        with store._transaction(), closing(ShadowObserver(self.shadow)) as observer:
            task = store._load(key(parked))
            _require(task == parked and task.wake_ref is None, 'native-observation-task-changed')
            record = _checkpoint(store, task)
            state = self._prepare(task, record, observer, now)
            reset = self._hint(state, now)
            _require(reset is not None, 'native-shadow-denial-unverified')
            due = reset + RESET_DELAY_SECONDS
            expires = self._deadline(task, reset)
            _require(type(expires) is int and due < expires <= reset + RESET_EXPIRY_SECONDS,
                     'native-read-authorization-window-invalid')
            _require(store._row("SELECT 1 FROM journal WHERE task_id=? AND generation=? "
                                "AND json_extract(payload, '$.event.action')=?",
                                (*key(task), Action.OBSERVE_AT.value)) is None,
                     'native-read-allowance-already-booked')
            payload = {'checkpoint': task.checkpoint_digest, 'binding': fingerprint(task.binding),
                       'sample': fingerprint(state), 'shadow': str(self.shadow),
                       'clock': asdict(self.stamp), 'expires_at': expires}
            payload.update(self._grant_fields(task, reset))
            event = _event(task, Action.OBSERVE_AT, now, wake_ref='observe:' + _hash(canonical(payload)))
            return store._commit(task, reduce(task, event), 'event',
                                 canonical({'event': asdict(event), 'due_at': due, 'read_grant': payload}), due)


class IntegratedObservation(NativeObservation):
    """Diagnostic account observation under the approval sealed at foreground start."""

    def __init__(self, shadow, scope, stamp, *, hint_reply=None):
        super().__init__(shadow, scope, None, stamp)
        self.hint_reply = hint_reply

    def schedule(self, store, parked):
        if self.hint_reply is not None:
            parked = self.refresh_hint(store, parked)
        return self._schedule(store, parked)

    def refresh_hint(self, store, parked):
        """Use the independent initial allowance, only when the matched cached hint is unusable."""
        now = self.stamp.now
        with store._transaction(), closing(ShadowObserver(self.shadow)) as observer:
            task = store._load(key(parked))
            _require(task == parked and task.wake_ref is None and now < task.contract.expires_at,
                     'initial-advisory-authorization-stale')
            record = _checkpoint(store, task)
            _verify_advisory_binding(task, self.scope)
            identity = {'account_receipt': self.scope.account_receipt, 'auth_generation': self.scope.auth_generation}
            binding = observer.advisory_scope(**identity)
            state = observer._load(now)
            _require(binding is not None and (state.scope is None or (state.scope, state.session_ref) == binding)
                     and state.ticket is None, 'initial-advisory-account-unverified')
            if _reset_hint(state, now) is not None:
                return task
            _require(record.get('continuity', {}).get('hint_reads', 0) == 1, 'initial-advisory-read-not-approved')
            events = _continuity_events(store, task)
            _require(not any(event.get('action') == Action.OBSERVE_AT.value
                             or event.get('evidence_ref') == 'offline-continuity:hint-read-consumed'
                             for event in events), 'initial-advisory-already-closed')
            consumed = _audit(store, task, now, 'hint-read-consumed')
        with store._transaction(), closing(ShadowObserver(self.shadow)) as observer:
            _require(store._load(key(consumed)) == consumed, 'initial-advisory-authorization-revoked')
            _require(observer._load(now) == state, 'initial-advisory-scope-changed')
            quota_scope, authority = binding
            read = AccountReadGrant(quota_scope.account_ref, authority, now,
                                    min(now + 20, task.contract.expires_at), True)
            ticket = observer.claim_advisory(read, now, **identity)
            if ticket is not None:
                try:
                    reply = _parse(_read_fixture(self.hint_reply), 5)
                    observer.ingest_advisory(ticket, read, reply, now, **identity)
                except (ContractError, OSError, ValueError):
                    observer.fail(ticket, now)
            sample = observer._load(now)
            hint = _reset_hint(sample, now)
            account_unverified = bool({'account-identifier-unknown', 'account-mismatch'}.intersection(sample.issues))
            outcome = 'hint-account-unverified' if account_unverified else (
                'hint-observed' if hint is not None else 'hint-unverified')
            updated = _audit(store, consumed, now, outcome)
        _require(not account_unverified, 'initial-advisory-account-unverified')
        _require(hint is not None, 'initial-advisory-reset-hint-unverified')
        return updated

    def _prepare(self, task, record, observer, now):
        approval = record.get('continuity', {})
        _require(approval.get('mode') == 'offline-rehearsal' and approval.get('quota_reads') == 1,
                 'integrated-read-not-approved')
        _require(now < task.contract.expires_at, 'integrated-task-expired')
        return _advisory_match(task, observer, self.scope, now)

    def _deadline(self, task, reset):
        return min(task.contract.expires_at, reset + RESET_EXPIRY_SECONDS)

    def _grant_fields(self, task, reset):
        return super()._grant_fields(task, reset) | {
            'integrated': True, 'reset_hint': reset, 'request': task.contract.scope_digest,
        }


def _verify_advisory_binding(task, scope):
    _require(type(scope) is AdvisoryFixtureScope and scope.credential_ref == task.binding.account_ref
             and scope.config_fingerprint == task.binding.config_fingerprint,
             'integrated-account-or-settings-changed')


def _advisory_match(task, observer, scope, now):
    _verify_advisory_binding(task, scope)
    state = observer._load(now)
    _require(state.account_advisory and (state.scope, state.session_ref)
             == observer.advisory_scope(scope.account_receipt, scope.auth_generation),
             'integrated-account-scope-unverified')
    return state


def _audit(store, task, now, outcome, *, live=False, **data):
    prefix = 'live-continuity:' if live else 'offline-continuity:'
    event = _event(task, Action.AUDIT_CONTINUITY, now, evidence_ref=prefix + outcome)
    return store._commit(task, reduce(task, event), 'event',
                         canonical({'event': asdict(event), 'due_at': None, **data}))


def _continuity_events(store, task):
    return [json.loads(row['payload']).get('event', {}) for row in store._history(task)]


def integrated_status(store, task, approval, foreground_expiry, now):
    events = _continuity_events(store, task)
    retired = any(event.get('action') == Action.RETIRE_OBSERVATION.value for event in events)
    booked = any(event.get('action') == Action.OBSERVE_AT.value for event in events)
    outcomes = [event['evidence_ref'].split(':', 1)[1] for event in events
                if event.get('action') == Action.AUDIT_CONTINUITY.value]
    open_task = now < task.contract.expires_at and task.state in (State.REGISTERED, State.RUNNING, State.WAITING)
    live = approval['mode'] == 'experimental-observation'
    last_outcome = outcomes[-1] if outcomes else None
    if live:
        for event in reversed(events):
            if event.get('action') == Action.AUDIT_CONTINUITY.value:
                break
            if (event.get('action') == Action.RETIRE_OBSERVATION.value
                    and event.get('evidence_ref') == TIMER_REGISTRATION_FAILED):
                last_outcome = 'advisory-timer-registration-failed'
                break
    return {'continuity_mode': approval['mode'], 'foreground_expires_at': foreground_expiry,
            'task_expires_at': task.contract.expires_at,
            'hint_reads_remaining': (approval.get('hint_reads', 0)
                                     if open_task and not booked and 'hint-read-consumed' not in outcomes else 0),
            'quota_reads_remaining': approval['quota_reads'] if open_task and not retired else 0,
            'canary_turns_remaining': (approval['canary_turns']
                                       if open_task and (not retired or live and last_outcome == 'advisory-observed')
                                       and task.attempt < task.contract.max_attempts else 0),
            'manual_recovery_required': task.state in (State.WAITING, State.BLOCKED),
            'last_continuity_outcome': last_outcome}


def _retire(store, task, now, reason):
    event = _event(task, Action.RETIRE_OBSERVATION, now, evidence_ref=reason)
    return store._commit(task, reduce(task, event), 'event',
                         canonical({'event': asdict(event), 'due_at': None}))


def retire_observation(store, expected, now, *, confirmed):
    """Operator revocation, or expiry after the approved read window has closed."""
    with store._transaction():
        task = store._load(key(expected))
        _require(task == expected and is_experimental(task) and task.wake_ref,
                 'native-observation-task-changed')
        expired = now >= store._read_grant(task)['expires_at']
        _require(confirmed is True or expired, 'native-observation-revocation-requires-approval')
        return _retire(store, task, now, 'read-expired' if expired else 'read-revoked')


def _read_fixture(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as file:
        _require(stat.S_ISREG(os.fstat(file.fileno()).st_mode), 'offline-observation-fixture-required')
        raw = file.read(MAX_REPLY_BYTES + 1)
    _require(0 < len(raw) <= MAX_REPLY_BYTES, 'offline-observation-fixture-size-invalid')
    return raw


def _fixture_canary(data, task, record, capture):
    """Evaluate a simulated response. It cannot send a request or mutate the managed checkout."""
    _require(type(data) is dict and (data.get('thread'), data.get('binding'), data.get('checkpoint'),
             data.get('history'), data.get('request'), data.get('deniedTurn')) ==
             (task.binding.session_id, fingerprint(task.binding), task.checkpoint_digest,
              capture.native_history_ref, task.contract.request_digest, record['denied_turn']),
             'fixture-canary-binding-unverified')
    start = canonical(data.get('start')).encode()
    if canary_rejected(start):
        return 'canary-provider-rejected'
    turn = started_turn_fixture(start)
    terminal = data.get('terminal')
    _require(turn != record['denied_turn'] and type(terminal) is dict and terminal == {
                                                     'threadId': task.binding.session_id, 'id': turn,
                                                     'status': 'completed', 'idle': True, 'unsettled_effects': 0},
             'fixture-canary-terminal-unverified')
    files = data.get('files')
    test = data.get('test')
    required = set(record['paths'])
    directories = record.get('directories', ())
    _require(type(files) is dict and required <= files.keys() and len(files) <= 128
             and all(path in required or any(path.startswith(directory + '/') for directory in directories)
                     for path in files)
             and all(type(content) is str for content in files.values())
             and all(text in files[path] for path, text in record['required_text'])
             and type(test) is dict and test.get('selector') == record['test']
             and completed_unittest(test, record['minimum_tests']), 'fixture-canary-independent-completion-unverified')
    previous = {row.path: row.worktree_digest for row in capture.manifest.artifacts}
    for path in files:
        _path(path)
    changed = sorted(path for path, content in files.items() if _hash(content) != previous.get(path))
    _require(previous.keys() <= files.keys() and data.get('effects') == [
        {'path': path, 'status': 'completed'} for path in changed
    ], 'fixture-canary-edit-receipts-unverified')
    return 'canary-fixture-completed'


def advisory_verdict(view, *, verified):
    if not verified or view.get('account_verified') is not True or view['eligible_to_resume'] is not None:
        return 'advisory-read-unverified'
    if view['ordinary_usage_allowed'] is False or DENIAL_ISSUES.intersection(view['issues']):
        return 'advisory-denied'
    if not view['windows'] or INVALID_WINDOWS.intersection(view['issues']):
        return 'advisory-read-unverified'
    return 'advisory-observed'


def _read_integrated(store, task, record, scope, state, observer, fixture, grant, now):
    expiry = min(grant['expires_at'], now + 20)
    read = AccountReadGrant(state.scope.account_ref, state.session_ref, now, expiry, True)
    identity = {'account_receipt': scope.account_receipt, 'auth_generation': scope.auth_generation}
    ticket = observer.claim_advisory(read, now, **identity)
    if ticket is None:
        verdict = 'advisory-read-unverified'
    else:
        try:
            result = _parse(_read_fixture(fixture / 'reply.json'), 5)
            verified = observer.ingest_advisory(ticket, read, result, now, **identity)
        except (ContractError, OSError, ValueError):
            observer.fail(ticket, now)
            verified = False
        verdict = advisory_verdict(observer.view(now), verified=verified)
    return _audit(store, task, now, verdict, read_fingerprint=fingerprint(observer._load(now))), verdict


def callback(database, fixture, identifier, projected, current):
    """Read one bounded file-only reply. There is no authenticated client in this callback."""
    with closing(OfflineTaskStore(database, existing_only=True)) as store:
        host = SystemdWake(store, observation_only=True)
        lease, reason = host.claim_lease(identifier, projected, current)
        if lease is None:
            return reason
        ticket = lease.ticket
        now = current.now
        with store._transaction():
            task = store._load((ticket.task_id, ticket.generation))
            if host.scheduler._entry(task, now)[0] != ticket or host.leases._get(key(task)) != lease:
                return 'wake-unavailable'
            grant = store._read_grant(task)
            try:
                record = _checkpoint(store, task)
                fixture_scope = json.loads(_read_fixture(fixture / 'scope.json'), object_pairs_hook=_unique)
                if grant.get('integrated') is True:
                    _require(grant['request'] == task.contract.scope_digest
                             and record.get('continuity', {}).get('quota_reads') == 1,
                             'integrated-read-not-approved')
                    scope = AdvisoryFixtureScope(**fixture_scope)
                else:
                    _require(type(fixture_scope) is dict and type(fixture_scope.get('periods')) is list,
                             'native-fixture-window-coverage-required')
                    scope = FixtureScope(**(fixture_scope | {'periods': tuple(fixture_scope['periods'])}))
                _require(scope_digest(scope) == grant['scope'], 'native-observation-scope-changed')
                with closing(ShadowObserver(Path(grant['shadow']))) as observer:
                    state = (_advisory_match(task, observer, scope, now) if type(scope) is AdvisoryFixtureScope
                             else _matched_shadow(task, record, observer, scope, now))
                    _require(fingerprint(state) == grant['sample'], 'native-shadow-sample-changed')
            except (ContractError, OSError, ValueError, TypeError, TrialError):
                _retire(store, task, now, 'read-scope-unverified')
                return 'read-scope-unverified'
            # Durable read allowance is consumed before opening the quota reply.
            consumed = _retire(store, task, now, 'read-consumed')
        if type(scope) is AdvisoryFixtureScope:
            with store._transaction(), closing(ShadowObserver(Path(grant['shadow']))) as observer:
                if store._load(key(consumed)) != consumed:
                    return 'read-authorization-revoked'
                state = _advisory_match(consumed, observer, scope, now)
                if fingerprint(state) != grant['sample']:
                    return 'native-shadow-sample-changed'
                observed, verdict = _read_integrated(store, consumed, record, scope, state, observer, fixture, grant, now)
            if verdict != 'advisory-observed' or record['continuity']['canary_turns'] != 1:
                return verdict
            return _rehearse_canary(store, observed, record, fixture, grant, now)
        with store._transaction(), closing(ShadowObserver(Path(grant['shadow']))) as observer:
            if store._load(key(consumed)) != consumed:
                return 'read-authorization-revoked'
            state = _matched_shadow(consumed, record, observer, scope, now)
            if fingerprint(state) != grant['sample']:
                return 'native-shadow-sample-changed'
            read = observer.claim(now, expected=state)
            if read is None:
                return 'shadow-read-not-claimed'
            try:
                result = _parse(_read_fixture(fixture / 'reply.json'), 5)
                if not observer.ingest(read, result, now):
                    return 'shadow-scope-or-response-unverified'
                fresh = observer._load(now)
                if (_covered(fresh, scope) and {w.meter for w in fresh.windows} == {w.meter for w in state.windows}
                        and observer.view(now)['eligible_to_resume'] is None):
                    return 'shadow-observed'
                return 'shadow-scope-or-response-unverified'
            except (ContractError, OSError, ValueError):
                observer.fail(read, now)
                return 'shadow-read-failed'


def _rehearse_canary(store, observed, record, fixture, grant, now):
    with store._transaction(), closing(ShadowObserver(Path(grant['shadow']))) as observer:
        if store._load(key(observed)) != observed:
            return 'canary-authorization-revoked'
        if observed.attempt >= observed.contract.max_attempts:
            _audit(store, observed, now, 'canary-turn-budget-exhausted')
            return 'canary-turn-budget-exhausted'
        capture = store._capture(observed, store._checkpoint(observed))
        record = _checkpoint(store, observed)
        latest = observer._load(now)
        approved_receipt = json.loads(store._row(
            'SELECT payload FROM journal WHERE task_id=? AND generation=? AND revision=?',
            (*key(observed), observed.revision))['payload'])
        if (record.get('continuity', {}).get('canary_turns') != 1
                or approved_receipt['event'].get('evidence_ref') != 'offline-continuity:advisory-observed'
                or latest.received_at != now or not grant['reset_hint'] < now < min(grant['expires_at'], observed.contract.expires_at)
                or grant['checkpoint'] != observed.checkpoint_digest or not latest.account_advisory
                or fingerprint(latest) != approved_receipt.get('read_fingerprint')
                or latest.permission is False or UNRESOLVED_DENIAL in latest.issues):
            return 'canary-advisory-unverified'
        sealed = _audit(store, observed, now, 'canary-fixture-consumed')
    try:
        data = json.loads(_read_fixture(fixture / 'canary.json'), object_pairs_hook=_unique)
        verdict = _fixture_canary(data, sealed, record, capture)
    except (ContractError, OSError, TypeError, ValueError):
        verdict = 'canary-fixture-unverified'
    with store._transaction():
        if store._load(key(sealed)) != sealed:
            return 'canary-authorization-revoked'
        _audit(store, sealed, now, verdict)
    return verdict


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True, type=Path)
    parser.add_argument('--fixture', required=True, type=Path)
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('preview')
    worker = commands.add_parser('callback')
    worker.add_argument('identifier')
    worker.add_argument('boot')
    worker.add_argument('wall', type=int)
    worker.add_argument('boottime', type=int)
    args = parser.parse_args(argv)
    try:
        current = ClockStamp.read()
        if args.action == 'preview':
            with closing(OfflineTaskStore(args.db, existing_only=True)) as store:
                units = SystemdWake(store, observation_only=True).units(
                    current, args.db, Path(sys.executable), Path.cwd(), fixture=args.fixture)
            output = {'mode': 'native-offline-observation', 'units': [asdict(unit) for unit in units]}
        else:
            projected = ClockStamp(args.boot, args.wall, args.boottime)
            output = {'mode': 'native-offline-observation',
                      'result': callback(args.db, args.fixture, args.identifier, projected, current)}
        print(json.dumps(output))
        return 0
    except (ContractError, OSError, ValueError, TypeError, KeyError, sqlite3.Error, TrialError):
        print(json.dumps({'mode': 'native-offline-observation', 'result': 'state-or-clock-unavailable'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
