"""Durable observation bookings, checkpoint verification and native task status."""

from contextlib import closing
from dataclasses import asdict
import json
from pathlib import Path

from continuum.capture import verify_workspace
from continuum.codec import canonical
from continuum.lifecycle import Action, ContractError, Event, State, is_experimental
from continuum.portability import fingerprint
from continuum.quota_observer import DENIAL_ISSUES, ShadowObserver

from .experimental_runtime import key, request_record
from .protocol import digest

RECENT_SECONDS = 300
RESET_DELAY_SECONDS = 60
RESET_EXPIRY_SECONDS = 360
TIMER_REGISTRATION_FAILED = 'live-advisory-timer-registration-failed'
INVALID_WINDOWS = {'bucket-id-mismatch', 'legacy-alias-unresolved', 'invalid-window', 'invalid-bucket'}


def require_contract(condition, reason):
    if not condition:
        raise ContractError(reason)


def bound_event(task, action, now, **fields):
    return Event(*key(task), task.revision, task.attempt, action, now, task.binding.binding_id,
                 task.ownership_epoch, binding=task.binding, **fields)


def verified_limit_checkpoint(store, task):
    require_contract(is_experimental(task) and task.state == State.WAITING and task.checkpoint_ref,
             'native-task-not-parked')
    record = request_record(store, task)
    require_contract(record.get('mode') == 'native-workspace', 'observation-requires-native-workspace')
    capture = store.capture_for(task)
    require_contract(capture.next_action_ref == 'manual-recovery-only'
             and capture.progress_ref.startswith('native-manifest:'), 'native-checkpoint-not-verified')
    drain = store.journal_record(task, capture.source.revision)
    prior = store.journal_record(task, capture.source.revision - 1)
    denied = json.loads(drain['payload'])['event']
    ended = json.loads(prior['payload'])['event']
    history_digest = capture.native_history_ref.removeprefix('codex-history:')
    require_contract(denied['action'] == Action.DRAIN.value and denied['evidence_ref'] == 'terminal-usage-limit:' + history_digest
             and ended['action'] == Action.TURN_ENDED.value and ended['evidence_ref'].startswith('native-turn:'),
             'native-terminal-usage-limit-required')
    verify_workspace(capture, Path(record['workspace']), explicitly_authorized=True, reject_ignored=True)
    return record | {'denied_turn': ended['evidence_ref'].removeprefix('native-turn:')}


def record_observation(store, task, now, outcome, *, live=False, **data):
    prefix = 'live-continuity:' if live else 'offline-continuity:'
    event = bound_event(task, Action.AUDIT_CONTINUITY, now, evidence_ref=prefix + outcome)
    return store.apply_experimental_event(task, event, metadata=data)


def continuity_events(store, task):
    return [json.loads(row['payload']).get('event', {}) for row in store.journal_entries(task)]


def integrated_status(store, task, approval, foreground_expiry, now):
    events = continuity_events(store, task)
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


def retire_read(store, task, now, reason):
    event = bound_event(task, Action.RETIRE_OBSERVATION, now, evidence_ref=reason)
    return store.apply_experimental_event(task, event)


def retire_observation(store, expected, now, *, confirmed):
    """Operator revocation, or expiry after the approved read window has closed."""
    with store.transaction():
        task = store.task_in_transaction(*key(expected))
        require_contract(task == expected and is_experimental(task) and task.wake_ref,
                 'native-observation-task-changed')
        expired = now >= store.observation_grant(task)['expires_at']
        require_contract(confirmed is True or expired, 'native-observation-revocation-requires-approval')
        return retire_read(store, task, now, 'read-expired' if expired else 'read-revoked')


def advisory_verdict(view, *, verified):
    if not verified or view.get('account_verified') is not True or view['eligible_to_resume'] is not None:
        return 'advisory-read-unverified'
    if view['ordinary_usage_allowed'] is False or DENIAL_ISSUES.intersection(view['issues']):
        return 'advisory-denied'
    if not view['windows'] or INVALID_WINDOWS.intersection(view['issues']):
        return 'advisory-read-unverified'
    return 'advisory-observed'


class ObservationWake:
    """Bind an already verified checkpoint and exact read approval to one durable Wake."""

    def __init__(self, shadow, stamp):
        self.shadow = Path(shadow).absolute()
        self.stamp = stamp

    def _schedule(self, store, parked):
        now = self.stamp.now
        with store.transaction(), closing(ShadowObserver(self.shadow)) as observer:
            task = store.task_in_transaction(*key(parked))
            require_contract(task == parked and task.wake_ref is None, 'native-observation-task-changed')
            record = verified_limit_checkpoint(store, task)
            state = self._prepare(task, record, observer, now)
            reset = self._hint(state, now)
            require_contract(reset is not None, 'native-shadow-denial-unverified')
            due = reset + RESET_DELAY_SECONDS
            expires = self._deadline(task, reset)
            require_contract(type(expires) is int and due < expires <= reset + RESET_EXPIRY_SECONDS,
                     'native-read-authorization-window-invalid')
            require_contract(not any(event.get('action') == Action.OBSERVE_AT.value
                             for event in continuity_events(store, task)), 'native-read-allowance-already-booked')
            payload = {'checkpoint': task.checkpoint_digest, 'binding': fingerprint(task.binding),
                       'sample': fingerprint(state), 'shadow': str(self.shadow),
                       'clock': asdict(self.stamp), 'expires_at': expires}
            payload.update(self._grant_fields(task, reset))
            event = bound_event(task, Action.OBSERVE_AT, now, wake_ref='observe:' + digest(canonical(payload).encode()))
            return store.apply_experimental_event(task, event, due_at=due, read_grant=payload)
