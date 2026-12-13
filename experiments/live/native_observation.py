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

from continuum.capture import verify_workspace
from continuum.codec import canonical
from continuum.codex_adapter import MAX_REPLY_BYTES, _parse, _unique
from continuum.lifecycle import Action, ContractError, Event, State, is_experimental, reduce
from continuum.portability import fingerprint
from continuum.quota_observer import DURATIONS, ShadowObserver
from continuum.store import OfflineTaskStore, _hash
from continuum.systemd_wake import ClockStamp, SystemdWake
from experiments.live.execution_control_trial import TrialError
from experiments.live.experimental_runtime import key, request_record

RECENT_SECONDS = 300
RESET_DELAY_SECONDS = 60
RESET_EXPIRY_SECONDS = 360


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
    return record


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


class NativeObservation:
    """A narrow binding of the existing task checkpoint, observation Wake and Shadow database."""

    def __init__(self, shadow, scope, approval, stamp):
        self.shadow = Path(shadow).absolute()
        self.scope = scope
        self.approval = approval
        self.stamp = stamp

    def schedule(self, store, parked):
        now = self.stamp.now
        grant = self.approval
        _require(type(grant) is ReadApproval and grant.confirmed is True and grant.task_digest == fingerprint(parked),
                 'explicit-native-read-approval-required')
        _require(type(self.scope) is FixtureScope and grant.scope_digest == scope_digest(self.scope),
                 'native-account-or-observation-scope-unverified')
        with store._transaction(), closing(ShadowObserver(self.shadow)) as observer:
            task = store._load(key(parked))
            _require(task == parked and task.wake_ref is None, 'native-observation-task-changed')
            record = _checkpoint(store, task)
            state = _matched_shadow(task, record, observer, self.scope, now)
            _require(state.received_at is not None and 0 <= now - state.received_at <= RECENT_SECONDS
                     and state.permission is False and state.ticket is None
                     and not {'bucket-id-mismatch', 'legacy-alias-unresolved', 'invalid-window', 'invalid-bucket'}
                         .intersection(state.issues), 'native-shadow-denial-unverified')
            full = [w.reset_hint_at for w in state.windows if w.used_percent == 100]
            _require(full and all(hint is not None and hint > now for hint in full),
                     'native-reset-hint-unverified')
            reset = max(full)
            due = reset + RESET_DELAY_SECONDS
            _require(type(grant.expires_at) is int and due < grant.expires_at <= reset + RESET_EXPIRY_SECONDS,
                     'native-read-authorization-window-invalid')
            _require(store._row("SELECT 1 FROM journal WHERE task_id=? AND generation=? "
                                "AND json_extract(payload, '$.event.action')=?",
                                (*key(task), Action.OBSERVE_AT.value)) is None,
                     'native-read-allowance-already-booked')
            payload = {'checkpoint': task.checkpoint_digest, 'binding': fingerprint(task.binding),
                       'scope': grant.scope_digest, 'sample': fingerprint(state), 'shadow': str(self.shadow),
                       'clock': asdict(self.stamp), 'expires_at': grant.expires_at}
            event = _event(task, Action.OBSERVE_AT, now, wake_ref='observe:' + _hash(canonical(payload)))
            return store._commit(task, reduce(task, event), 'event',
                                 canonical({'event': asdict(event), 'due_at': due, 'read_grant': payload}), due)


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
                _require(type(fixture_scope) is dict and type(fixture_scope.get('periods')) is list,
                         'native-fixture-window-coverage-required')
                scope = FixtureScope(**(fixture_scope | {'periods': tuple(fixture_scope['periods'])}))
                _require(scope_digest(scope) == grant['scope'], 'native-observation-scope-changed')
                with closing(ShadowObserver(Path(grant['shadow']))) as observer:
                    state = _matched_shadow(task, record, observer, scope, now)
                    _require(fingerprint(state) == grant['sample'], 'native-shadow-sample-changed')
            except (ContractError, OSError, ValueError, TypeError, TrialError):
                _retire(store, task, now, 'read-scope-unverified')
                return 'read-scope-unverified'
            # Durable read allowance is consumed before opening the quota reply.
            consumed = _retire(store, task, now, 'read-consumed')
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
