"""M3.4 conservative restart reconciliation; synthetic host reports only."""
from dataclasses import dataclass
from enum import Enum
from hashlib import sha256

from .capture import verify_workspace
from .codec import encode
from .lifecycle import Action, ContractError, State, Task, TERMINAL, _digest, _integer, is_restart_trial
from .portability import fingerprint


class HostState(str, Enum):
    IDLE = 'idle'
    ACTIVE = 'active'
    MISSING = 'missing'
    UNKNOWN = 'unknown'


@dataclass(frozen=True, slots=True)
class HostObservation:
    task_digest: str
    binding_digest: str
    history_digest: str
    observed_at: int
    state: HostState
    inventory_complete: bool
    effects_settled: bool
    receipt_digest: str
    launch_digest: str | None = None

    def __post_init__(self):
        for v in (self.task_digest,self.binding_digest,self.history_digest,self.receipt_digest):
            _digest(v)
        _integer(self.observed_at)
        if type(self.state) is not HostState or type(self.inventory_complete) is not bool or type(self.effects_settled) is not bool:
            raise ContractError('invalid synthetic host observation')
        if self.launch_digest is not None:
            _digest(self.launch_digest)
            if self.state != HostState.ACTIVE:
                raise ContractError('unexpected launch receipt')


@dataclass(frozen=True, slots=True)
class RecoveryResult:
    task: Task
    reason: str
    action: Action | None = None


def history_digest(evidence):
    return sha256(evidence.native_history_ref.encode('utf-8')).hexdigest()


def assess(task, evidence, wake, observation, now, *, root, explicitly_authorized=False, quota_ready=None, trial_signal=False):
    """Return a conservative candidate; called inside the store transaction.

    A fresh synthetic report is an assertion, not proof of host state. The
    caller must hold workspace quiescence through inspection and commit.
    """
    _integer(now)
    if type(task) is not Task or now < task.updated_at or type(quota_ready) not in (bool,type(None)) or type(explicitly_authorized) is not bool:
        raise ContractError('invalid recovery input')
    if type(trial_signal) is not bool or trial_signal != is_restart_trial(task) or (trial_signal and quota_ready is not None):
        raise ContractError('invalid restart trial admission')
    if task.state in TERMINAL or task.state in (State.REGISTERED,State.BLOCKED):
        return RecoveryResult(task,'no-recovery-action')
    def block(reason): return RecoveryResult(task,reason,Action.BLOCK)
    if now >= task.contract.expires_at:
        return block('authorization-expired')
    if task.state in (State.RUNNING,State.DRAINING,State.TRANSFERRING):
        return block('interrupted-action-unreconciled')
    if task.state not in (State.WAITING,State.RESUMING):
        raise ContractError('unsupported recovery state')
    if evidence is None:
        return block('durable-capture-required')
    if observation is None:
        return block('host-state-unavailable')
    if type(observation) is not HostObservation:
        raise ContractError('invalid host observation')
    encode(observation)
    if observation.task_digest != fingerprint(task) or observation.observed_at != now:
        raise ContractError('stale or foreign recovery observation')
    source=evidence.source
    if (task.binding != source.binding or task.contract != source.contract or task.ownership_epoch != source.ownership_epoch
            or observation.binding_digest != fingerprint(task.binding) or observation.history_digest != history_digest(evidence)):
        return block('host-binding-or-history-mismatch')
    expected_attempt=source.attempt+(task.state==State.RESUMING)
    if task.attempt != expected_attempt:
        return block('attempt-lineage-uncertain')
    if not observation.inventory_complete or not observation.effects_settled:
        return block('unresolved-host-effects')
    if task.state==State.WAITING and observation.state!=HostState.IDLE:
        return block('source-not-confirmed-idle')
    if task.state==State.RESUMING and (observation.state!=HostState.ACTIVE or observation.launch_digest is None):
        return block('launch-outcome-uncertain')
    if not explicitly_authorized or root is None:
        return block('workspace-inspection-not-authorized')
    try:
        verify_workspace(evidence,root,explicitly_authorized=True)
    except ContractError:
        return block('workspace-unverified')
    if task.state==State.RESUMING:
        return RecoveryResult(task,'existing-launch-confirmed',Action.LAUNCHED)
    if task.attempt>=task.contract.max_attempts:
        return block('attempt-budget-exhausted')
    if wake is None:
        return block('wake-unavailable')
    if now<wake['due_at'] or (not trial_signal and quota_ready is not True):
        return RecoveryResult(task,'wake-or-quota-not-ready')
    if trial_signal:
        return RecoveryResult(task,'injected-controller-restart-signal',Action.TRIAL_WAKE)
    return RecoveryResult(task,'resume-candidate',Action.WAKE)
