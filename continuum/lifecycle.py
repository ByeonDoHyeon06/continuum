"""Deterministic lifecycle contracts. No provider, I/O or scheduler."""
from dataclasses import dataclass, replace
from enum import Enum


class ContractError(ValueError):
    pass


class State(str, Enum):
    REGISTERED = 'registered'
    RUNNING = 'running'
    DRAINING = 'draining'
    WAITING = 'waiting'
    RESUMING = 'resuming'
    TRANSFERRING = 'transferring'
    BLOCKED = 'blocked'
    COMPLETED = 'completed'
    CANCELED = 'canceled'
    FAILED = 'failed'


class Action(str, Enum):
    START = 'start'
    PILOT_TURN = 'pilot_turn'
    CANARY_TURN = 'canary_turn'
    DRAIN = 'drain'
    CHECKPOINT = 'checkpoint'
    OBSERVE_AT = 'observe_at'
    RETIRE_OBSERVATION = 'retire_observation'
    AUDIT_CONTINUITY = 'audit_continuity'
    DEFER = 'defer'
    WAKE = 'wake'
    TRIAL_WAKE = 'trial_wake'
    LAUNCHED = 'launched'
    QUOTA_DENIED = 'quota_denied'
    TURN_ENDED = 'turn_ended'
    COMPLETE = 'complete'
    BLOCK = 'block'
    CANCEL = 'cancel'
    SUPERSEDE = 'supersede'
    FAIL = 'fail'


class Support(str, Enum):
    UNKNOWN = 'unknown'
    UNSUPPORTED = 'unsupported'
    MOCKED = 'mocked'
    VERIFIED = 'verified'


@dataclass(frozen=True, slots=True)
class Capabilities:
    observation: Support = Support.UNKNOWN
    safe_pause: Support = Support.UNKNOWN
    exact_resume: Support = Support.UNKNOWN
    scheduler: Support = Support.UNKNOWN
    completion: Support = Support.UNKNOWN
    schema_version: int = 1

    def __post_init__(self):
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise ContractError('unsupported capability schema')
        if not all(isinstance(v, Support) for v in (self.observation, self.safe_pause,
                   self.exact_resume, self.scheduler, self.completion)):
            raise ContractError('invalid support value')


def _ref(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 4096:
        raise ContractError('invalid reference')


def _integer(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ContractError('invalid integer')


def _refs(values):
    if type(values) is not tuple:
        raise ContractError('expected unique immutable references')
    for value in values:
        _ref(value)
    if len(set(values)) != len(values):
        raise ContractError('duplicate reference')


def _digest(value):
    if not isinstance(value, str) or len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
        raise ContractError('invalid sha256 digest')


@dataclass(frozen=True, slots=True)
class ExecutionBinding:
    provider: str
    account_ref: str
    session_id: str
    workspace_id: str
    config_fingerprint: str
    authority_fingerprint: str
    binding_id: str
    ownership_epoch: int
    authority_ref: str
    allowed_actions: tuple[str, ...]
    data_classes: tuple[str, ...]

    def __post_init__(self):
        for value in (self.provider, self.account_ref, self.session_id, self.workspace_id,
                      self.config_fingerprint, self.authority_fingerprint, self.binding_id, self.authority_ref):
            _ref(value)
        _integer(self.ownership_epoch, 1)
        _refs(self.allowed_actions)
        _refs(self.data_classes)


@dataclass(frozen=True, slots=True)
class RequestContract:
    task_id: str
    generation: int
    request_ref: str
    scope_ref: str
    criteria: tuple[str, ...]
    expires_at: int
    max_attempts: int
    opted_in: bool
    request_digest: str
    scope_digest: str
    workspace_id: str
    authorization_ref: str
    allowed_actions: tuple[str, ...]
    data_classes: tuple[str, ...]
    schema_version: int = 1

    def __post_init__(self):
        for value in (self.task_id, self.request_ref, self.scope_ref):
            _ref(value)
        _integer(self.generation, 1)
        _integer(self.expires_at, 1)
        _integer(self.max_attempts, 1)
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise ContractError('unsupported task schema')
        if self.opted_in is not True:
            raise ContractError('explicit opt-in required')
        _digest(self.request_digest)
        _digest(self.scope_digest)
        _ref(self.workspace_id)
        _ref(self.authorization_ref)
        _refs(self.allowed_actions)
        _refs(self.data_classes)
        if type(self.criteria) is not tuple or not self.criteria:
            raise ContractError('criteria must be a nonempty immutable tuple')
        for criterion in self.criteria:
            _ref(criterion)
        if len(set(self.criteria)) != len(self.criteria):
            raise ContractError('duplicate criterion')


@dataclass(frozen=True, slots=True)
class Task:
    contract: RequestContract
    binding: ExecutionBinding | None
    ownership_epoch: int
    state: State = State.REGISTERED
    revision: int = 0
    attempt: int = 0
    updated_at: int = 0
    checkpoint_ref: str | None = None
    checkpoint_digest: str | None = None
    wake_ref: str | None = None
    completion_ref: str | None = None
    pending_transfer_digest: str | None = None
    last_transfer_ref: str | None = None
    transfer_receipts: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Event:
    task_id: str
    generation: int
    revision: int
    attempt: int
    action: Action
    at: int
    binding_id: str | None
    ownership_epoch: int
    binding: ExecutionBinding | None = None
    checkpoint_ref: str | None = None
    checkpoint_digest: str | None = None
    wake_ref: str | None = None
    evidence_ref: str | None = None
    verified_criteria: tuple[str, ...] = ()
    quota_ready: bool = False
    schema_version: int = 1

    def __post_init__(self):
        _ref(self.task_id)
        for value, minimum in ((self.generation, 1), (self.revision, 0), (self.attempt, 0), (self.at, 0)):
            _integer(value, minimum)
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise ContractError('unsupported event schema')
        if not isinstance(self.action, Action) or type(self.quota_ready) is not bool:
            raise ContractError('invalid event')
        _integer(self.ownership_epoch, 1)
        if self.binding_id is not None:
            _ref(self.binding_id)
        if self.binding is not None and not isinstance(self.binding, ExecutionBinding):
            raise ContractError('invalid binding')
        for value in (self.checkpoint_ref, self.wake_ref, self.evidence_ref):
            if value is not None:
                _ref(value)
        if self.checkpoint_digest is not None:
            _digest(self.checkpoint_digest)
        if type(self.verified_criteria) is not tuple:
            raise ContractError('invalid criteria evidence')
        for value in self.verified_criteria:
            _ref(value)


TERMINAL = frozenset({State.COMPLETED, State.CANCELED, State.FAILED})
_TRANSITIONS = {
    State.REGISTERED: {Action.START: State.RUNNING},
    State.RUNNING: {Action.DRAIN: State.DRAINING, Action.TURN_ENDED: State.RUNNING, Action.PILOT_TURN: State.RUNNING,
                    Action.COMPLETE: State.COMPLETED},
    State.DRAINING: {Action.CHECKPOINT: State.WAITING, Action.TURN_ENDED: State.DRAINING,
                     Action.COMPLETE: State.COMPLETED},
    State.WAITING: {Action.OBSERVE_AT: State.WAITING, Action.RETIRE_OBSERVATION: State.WAITING,
                    Action.AUDIT_CONTINUITY: State.WAITING, Action.CANARY_TURN: State.RUNNING,
                    Action.DEFER: State.WAITING, Action.WAKE: State.RESUMING,
                    Action.TRIAL_WAKE: State.RESUMING},
    State.RESUMING: {Action.LAUNCHED: State.RUNNING, Action.QUOTA_DENIED: State.WAITING},
    State.TRANSFERRING: {},
    State.BLOCKED: {},
}


MVP_REGISTRATION_PROVIDER = 'codex:operator-registration'
EXPERIMENTAL_PROVIDER = 'codex:experimental'
NATIVE_WORKSPACE_SCOPE = 'native-local-workspace'
RESTART_TRIAL_PROVIDER = 'codex-controller-restart-trial'
RESTART_TRIAL_TASK = 'controller-restart-trial'
RESTART_TRIAL_SIGNAL = 'operator-approved-controller-restart-test'
RESTART_TRIAL_REPEAT_SIGNAL = 'operator-approved-controller-repeat-test'
RESTART_TRIAL_AUTHORIZATIONS = {2: RESTART_TRIAL_SIGNAL, 3: RESTART_TRIAL_REPEAT_SIGNAL}


def is_experimental(task):
    return task.binding is not None and task.binding.provider == EXPERIMENTAL_PROVIDER


def is_restart_trial(task):
    return (task.binding is not None and task.binding.provider == RESTART_TRIAL_PROVIDER
            and task.contract.task_id == RESTART_TRIAL_TASK and task.contract.generation == 1
            and task.ownership_epoch == task.binding.ownership_epoch == 1
            and task.contract.authorization_ref == task.binding.authority_ref
                == RESTART_TRIAL_AUTHORIZATIONS.get(task.contract.max_attempts)
            and task.contract.allowed_actions == task.binding.allowed_actions == ('read', 'write')
            and task.contract.data_classes == task.binding.data_classes == ('code',)
            and task.last_transfer_ref is None)


def validate_binding(contract: RequestContract, binding: ExecutionBinding) -> None:
    if not isinstance(binding, ExecutionBinding) or binding.workspace_id != contract.workspace_id:
        raise ContractError('workspace or binding mismatch')
    if not set(binding.allowed_actions) <= set(contract.allowed_actions) or not set(binding.data_classes) <= set(contract.data_classes):
        raise ContractError('binding expands request authority')


def register(contract: RequestContract, binding: ExecutionBinding, at: int) -> Task:
    _integer(at)
    if not isinstance(contract, RequestContract) or at >= contract.expires_at:
        raise ContractError('invalid or expired authorization')
    validate_binding(contract, binding)
    if binding.ownership_epoch != 1 or binding.authority_ref != contract.authorization_ref:
        raise ContractError('initial binding authorization mismatch')
    return Task(contract=contract, binding=binding, ownership_epoch=1, updated_at=at)


def reduce(task: Task, event: Event) -> Task:
    """Return a candidate state; caller must authenticate evidence and commit by CAS.

    A reducer result is never authority to launch a host or register a wake.
    M1.3 must atomically persist WAITING/checkpoint/wake and enforce revisions.
    """
    c = task.contract
    if task.state in TERMINAL:
        raise ContractError('terminal task')
    if (event.task_id, event.generation, event.revision, event.attempt) != (c.task_id, c.generation, task.revision, task.attempt):
        raise ContractError('stale or foreign event')
    active_id = task.binding.binding_id if task.binding else None
    if (event.binding_id, event.ownership_epoch) != (active_id, task.ownership_epoch):
        raise ContractError('stale or foreign execution owner')
    if event.binding is not None and event.binding != task.binding:
        raise ContractError('binding mismatch')
    if event.at < task.updated_at:
        raise ContractError('nonmonotonic event time')
    action = event.action
    if task.binding and task.binding.provider == MVP_REGISTRATION_PROVIDER and action != Action.CANCEL:
        raise ContractError('operator registration has no execution authority')
    if is_experimental(task) and action not in (
            Action.START, Action.PILOT_TURN, Action.DRAIN, Action.TURN_ENDED, Action.CHECKPOINT, Action.COMPLETE,
            Action.BLOCK, Action.FAIL, Action.CANCEL, Action.OBSERVE_AT, Action.RETIRE_OBSERVATION,
            Action.AUDIT_CONTINUITY, Action.CANARY_TURN):
        raise ContractError('experimental execution has no continuation authority')
    if action in (Action.CANCEL, Action.SUPERSEDE):
        target = State.CANCELED
    elif action == Action.FAIL:
        target = State.FAILED
    elif action == Action.BLOCK:
        target = State.BLOCKED
    else:
        target = _TRANSITIONS.get(task.state, {}).get(action)
        if target is None:
            raise ContractError('illegal transition')
    if action == Action.PILOT_TURN and (
            not is_experimental(task) or c.scope_ref != NATIVE_WORKSPACE_SCOPE or task.attempt != 1
            or c.max_attempts != 2 or not event.evidence_ref or not event.evidence_ref.startswith('native-unmet:')):
        raise ContractError('verified native Pilot continuation required')
    if action == Action.CANARY_TURN and (
            not is_experimental(task) or c.scope_ref != NATIVE_WORKSPACE_SCOPE or task.attempt < 1
            or task.wake_ref is not None or not task.checkpoint_digest or not event.evidence_ref
            or not event.evidence_ref.startswith('live-canary:')):
        raise ContractError('verified experimental Canary reservation required')
    if action in (Action.START, Action.PILOT_TURN, Action.CANARY_TURN, Action.WAKE, Action.TRIAL_WAKE,
                  Action.LAUNCHED, Action.COMPLETE):
        if task.binding is None or event.binding != task.binding:
            raise ContractError('binding mismatch')
    if action in (Action.START, Action.PILOT_TURN, Action.CANARY_TURN, Action.WAKE, Action.TRIAL_WAKE, Action.LAUNCHED):
        if event.at >= c.expires_at:
            raise ContractError('authorization expired')
    attempt = task.attempt
    if action in (Action.START, Action.PILOT_TURN, Action.CANARY_TURN, Action.WAKE, Action.TRIAL_WAKE):
        if attempt >= c.max_attempts:
            raise ContractError('attempt budget exhausted')
        attempt += 1
    checkpoint, wake, completion = task.checkpoint_ref, task.wake_ref, task.completion_ref
    checkpoint_digest = task.checkpoint_digest
    if action == Action.AUDIT_CONTINUITY and (not is_experimental(task) or task.wake_ref is not None
            or not checkpoint_digest or event.binding != task.binding or event.evidence_ref is None
            or not event.evidence_ref.startswith(('offline-continuity:', 'live-continuity:'))):
        raise ContractError('continuity audit requires a retired experimental Wake')
    if action in (Action.OBSERVE_AT, Action.RETIRE_OBSERVATION):
        if not is_experimental(task) or not checkpoint or not checkpoint_digest or event.binding != task.binding:
            raise ContractError('observation requires a captured experimental task')
        if action == Action.OBSERVE_AT:
            if wake is not None or not event.wake_ref or not event.wake_ref.startswith('observe:'):
                raise ContractError('invalid observation wake')
        elif wake is None or event.wake_ref is not None:
            raise ContractError('no observation wake to retire')
        wake = event.wake_ref

    if action in (Action.CHECKPOINT, Action.DEFER, Action.QUOTA_DENIED):
        parked = is_experimental(task) and action == Action.CHECKPOINT
        if event.checkpoint_ref is None or (event.wake_ref is None) != parked:
            raise ContractError('checkpoint and wake scope mismatch')
        if action == Action.CHECKPOINT:
            if event.checkpoint_digest is None:
                raise ContractError('checkpoint digest required')
            checkpoint_digest = event.checkpoint_digest
        elif event.checkpoint_ref != checkpoint or (event.checkpoint_digest is not None and event.checkpoint_digest != checkpoint_digest):
            raise ContractError('checkpoint mismatch')
        if not parked and event.wake_ref == wake:
            raise ContractError('wake must be replaced')
        checkpoint, wake = event.checkpoint_ref, event.wake_ref
    if action in (Action.WAKE, Action.TRIAL_WAKE):
        eligible = (is_restart_trial(task) and not event.quota_ready and event.evidence_ref == c.authorization_ref
                    if action == Action.TRIAL_WAKE else event.quota_ready and not is_restart_trial(task))
        if not eligible or wake is None or event.wake_ref != wake or checkpoint is None or checkpoint_digest is None:
            raise ContractError('wake not eligible')
    if action == Action.LAUNCHED and event.evidence_ref is None:
        raise ContractError('launch receipt required')
    if action == Action.COMPLETE:
        if event.evidence_ref is None or set(event.verified_criteria) != set(c.criteria):
            raise ContractError('completion evidence insufficient')
        completion = event.evidence_ref
    if target != State.WAITING:
        wake = None
    return replace(task, state=target, revision=task.revision + 1, attempt=attempt,
                   updated_at=event.at, checkpoint_ref=checkpoint, checkpoint_digest=checkpoint_digest, wake_ref=wake,
                   completion_ref=completion,
                   pending_transfer_digest=task.pending_transfer_digest if target == State.TRANSFERRING else None)
