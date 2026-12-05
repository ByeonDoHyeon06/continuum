"""Version-1 deterministic lifecycle contracts. No provider, I/O or scheduler."""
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
    BLOCKED = 'blocked'
    COMPLETED = 'completed'
    CANCELED = 'canceled'
    FAILED = 'failed'


class Action(str, Enum):
    START = 'start'
    DRAIN = 'drain'
    CHECKPOINT = 'checkpoint'
    DEFER = 'defer'
    WAKE = 'wake'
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


@dataclass(frozen=True, slots=True)
class Binding:
    provider: str
    account_ref: str
    session_id: str
    workspace_id: str
    config_fingerprint: str
    authority_fingerprint: str

    def __post_init__(self):
        for value in (self.provider, self.account_ref, self.session_id, self.workspace_id,
                      self.config_fingerprint, self.authority_fingerprint):
            _ref(value)


@dataclass(frozen=True, slots=True)
class TaskContract:
    task_id: str
    generation: int
    request_ref: str
    scope_ref: str
    criteria: tuple[str, ...]
    binding: Binding
    expires_at: int
    max_attempts: int
    opted_in: bool
    schema_version: int = 1

    def __post_init__(self):
        for value in (self.task_id, self.request_ref, self.scope_ref):
            _ref(value)
        _integer(self.generation, 1)
        _integer(self.expires_at, 1)
        _integer(self.max_attempts, 1)
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise ContractError('unsupported task schema')
        if self.opted_in is not True or not isinstance(self.binding, Binding):
            raise ContractError('explicit opt-in and binding required')
        if type(self.criteria) is not tuple or not self.criteria:
            raise ContractError('criteria must be a nonempty immutable tuple')
        for criterion in self.criteria:
            _ref(criterion)
        if len(set(self.criteria)) != len(self.criteria):
            raise ContractError('duplicate criterion')


@dataclass(frozen=True, slots=True)
class Task:
    contract: TaskContract
    state: State = State.REGISTERED
    revision: int = 0
    attempt: int = 0
    updated_at: int = 0
    checkpoint_ref: str | None = None
    wake_ref: str | None = None
    completion_ref: str | None = None


@dataclass(frozen=True, slots=True)
class Event:
    task_id: str
    generation: int
    revision: int
    attempt: int
    action: Action
    at: int
    binding: Binding | None = None
    checkpoint_ref: str | None = None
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
        if self.binding is not None and not isinstance(self.binding, Binding):
            raise ContractError('invalid binding')
        for value in (self.checkpoint_ref, self.wake_ref, self.evidence_ref):
            if value is not None:
                _ref(value)
        if type(self.verified_criteria) is not tuple:
            raise ContractError('invalid criteria evidence')
        for value in self.verified_criteria:
            _ref(value)


TERMINAL = frozenset({State.COMPLETED, State.CANCELED, State.FAILED})
_TRANSITIONS = {
    State.REGISTERED: {Action.START: State.RUNNING},
    State.RUNNING: {Action.DRAIN: State.DRAINING, Action.TURN_ENDED: State.RUNNING,
                    Action.COMPLETE: State.COMPLETED},
    State.DRAINING: {Action.CHECKPOINT: State.WAITING, Action.TURN_ENDED: State.DRAINING,
                     Action.COMPLETE: State.COMPLETED},
    State.WAITING: {Action.DEFER: State.WAITING, Action.WAKE: State.RESUMING},
    State.RESUMING: {Action.LAUNCHED: State.RUNNING, Action.QUOTA_DENIED: State.WAITING},
    State.BLOCKED: {},
}


def register(contract: TaskContract, at: int) -> Task:
    _integer(at)
    if not isinstance(contract, TaskContract) or at >= contract.expires_at:
        raise ContractError('invalid or expired authorization')
    return Task(contract=contract, updated_at=at)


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
    if event.at < task.updated_at:
        raise ContractError('nonmonotonic event time')
    action = event.action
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
    if action in (Action.START, Action.WAKE, Action.LAUNCHED, Action.COMPLETE):
        if event.binding != c.binding:
            raise ContractError('binding mismatch')
    if action in (Action.START, Action.WAKE, Action.LAUNCHED):
        if event.at >= c.expires_at:
            raise ContractError('authorization expired')
    attempt = task.attempt
    if action in (Action.START, Action.WAKE):
        if attempt >= c.max_attempts:
            raise ContractError('attempt budget exhausted')
        attempt += 1
    checkpoint, wake, completion = task.checkpoint_ref, task.wake_ref, task.completion_ref
    if action in (Action.CHECKPOINT, Action.DEFER, Action.QUOTA_DENIED):
        if event.checkpoint_ref is None or event.wake_ref is None:
            raise ContractError('checkpoint and wake required')
        if action != Action.CHECKPOINT and event.checkpoint_ref != checkpoint:
            raise ContractError('checkpoint mismatch')
        if event.wake_ref == wake:
            raise ContractError('wake must be replaced')
        checkpoint, wake = event.checkpoint_ref, event.wake_ref
    if action == Action.WAKE:
        if not event.quota_ready or wake is None or event.wake_ref != wake or checkpoint is None:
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
                   updated_at=event.at, checkpoint_ref=checkpoint, wake_ref=wake,
                   completion_ref=completion)
