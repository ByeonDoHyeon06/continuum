"""M3.1 fenced cooperative drain, synthetic evidence only."""
from dataclasses import dataclass
from enum import Enum

from .lifecycle import Action, ContractError, State, Task, _integer, is_restart_trial, is_experimental, _ref
from .simulation import FakeProvider, SimulationController, StepResult


class Effect(str, Enum):
    READ = 'read'
    MUTATION = 'mutation'
    UNKNOWN = 'unknown'


class Signal(str, Enum):
    SETTLED = 'settled'
    UNCERTAIN = 'uncertain'
    QUIESCENT = 'quiescent'
    FORCED = 'forced'
    NEW_OPERATION = 'new-operation'


class DrainStatus(str, Enum):
    DRAINING = 'draining'
    READY = 'ready'
    BLOCKED = 'blocked'


@dataclass(frozen=True, slots=True)
class Operation:
    operation_id: str
    effect: Effect

    def __post_init__(self):
        _ref(self.operation_id)
        if type(self.effect) is not Effect:
            raise ContractError('invalid effect')


@dataclass(frozen=True, slots=True)
class Fence:
    task_id: str
    generation: int
    revision: int
    attempt: int
    binding_id: str
    epoch: int

    @classmethod
    def of(cls, task):
        if type(task) is not Task or task.binding is None:
            raise ContractError('missing drain owner')
        return cls(task.contract.task_id, task.contract.generation, task.revision,
                   task.attempt, task.binding.binding_id, task.ownership_epoch)


@dataclass(frozen=True, slots=True)
class BoundaryEvent:
    fence: Fence
    sequence: int
    at: int
    signal: Signal
    receipt: str
    operation_id: str | None = None

    def __post_init__(self):
        if type(self.fence) is not Fence or type(self.signal) is not Signal:
            raise ContractError('invalid boundary event')
        _integer(self.sequence, 1); _integer(self.at); _ref(self.receipt)
        if self.signal in (Signal.SETTLED, Signal.UNCERTAIN, Signal.NEW_OPERATION):
            _ref(self.operation_id)
        elif self.operation_id is not None:
            raise ContractError('unexpected operation reference')


class DrainEpisode:
    """Single-caller fake drain episode, not a durable host supervisor.

    Inventory, settlement and quiescence are asserted synthetic receipts.
    Only an explicit boundary after every operation is settled can enable capture.
    """
    def __init__(self, task, *, at, deadline, operations, inventory_complete, inventory_receipt, restart_trial=False):
        if type(task) is not Task or task.state != State.DRAINING or task.binding is None or not (is_restart_trial(task) if restart_trial else (
                task.binding.provider.startswith('fake:') or is_experimental(task))):
            raise ContractError('synthetic draining task required')
        _integer(at); _integer(deadline); _ref(inventory_receipt)
        if at < task.updated_at or not at < deadline <= task.contract.expires_at:
            raise ContractError('invalid drain deadline')
        if (type(operations) is not tuple or len(operations) > 128 or any(type(o) is not Operation for o in operations)
                or len({o.operation_id for o in operations}) != len(operations) or type(inventory_complete) is not bool):
            raise ContractError('invalid operation inventory')
        self._task = task
        self._started_at = at
        self._operations = operations
        self._inventory_receipt = inventory_receipt
        self._events = []
        self._fence = Fence.of(task)
        self._deadline = deadline
        self._pending = {o.operation_id:o for o in operations}
        self._receipts = {inventory_receipt}
        self._sequence = 0
        self._event_at = self._now = at
        self._status = DrainStatus.DRAINING if inventory_complete else DrainStatus.BLOCKED
        self._reason = 'awaiting-boundary' if inventory_complete else 'inventory-unverified'

    @property
    def fence(self): return self._fence

    @property
    def status(self): return self._status

    @property
    def reason(self): return self._reason

    @property
    def pending(self): return tuple(sorted(self._pending))

    def _block(self, reason):
        self._status, self._reason = DrainStatus.BLOCKED, reason

    def expire(self, now):
        _integer(now)
        if now < self._now:
            raise ContractError('drain clock regressed')
        self._now = now
        if self.status != DrainStatus.BLOCKED and now >= self._deadline:
            self._block('drain-deadline-expired')
        return self.status

    def accept(self, event, *, now):
        if (type(event) is not BoundaryEvent or event.fence != self.fence or event.sequence != self._sequence+1
                or event.at < self._event_at or event.at > now or event.receipt in self._receipts):
            raise ContractError('stale, foreign or invalid boundary event')
        self.expire(now)
        if self.status == DrainStatus.BLOCKED:
            return self.status
        self._sequence, self._event_at = event.sequence, event.at
        self._receipts.add(event.receipt)
        self._events.append((event,now))
        if event.signal == Signal.FORCED:
            self._block('forced-interruption')
        elif event.signal == Signal.NEW_OPERATION:
            self._block('operation-started-after-drain')
        elif self.status == DrainStatus.READY:
            self._block('activity-after-boundary')
        elif event.signal == Signal.UNCERTAIN:
            self._block('operation-outcome-uncertain')
        elif event.signal == Signal.SETTLED:
            if event.operation_id not in self._pending:
                self._block('untracked-operation')
            else:
                del self._pending[event.operation_id]
        elif event.signal == Signal.QUIESCENT:
            if self._pending:
                self._block('boundary-with-pending-operations')
            else:
                self._status, self._reason = DrainStatus.READY, 'cooperative-boundary'
        return self.status

    def persist(self, controller, provider, task, now, *, due_at, passed_criteria=(), data_classes=()):
        """Apply only to the exact original draining revision via the mock store CAS."""
        if type(controller) is not SimulationController or type(provider) is not FakeProvider or task != self._task:
            raise ContractError('foreign drain persistence')
        controller._current(task, now, provider)
        self.expire(now)
        if not provider.pause:
            self._block('safe-pause-unsupported')
        if self.status == DrainStatus.BLOCKED:
            return StepResult('manual', controller.stop(task,now,action=Action.BLOCK),self.reason)
        if self.status != DrainStatus.READY:
            return StepResult('waiting',task,self.reason)
        return controller.checkpoint(provider,task,now,due_at=due_at,
                                     passed_criteria=passed_criteria,data_classes=data_classes)

    def capture(self, controller, provider, task, now, *, root, allowed_paths, due_at,
                native_history_ref, progress_ref, next_action_ref, criteria, data_classes=(),
                explicitly_authorized=False):
        """Durable evidence-bearing path; old checkpoint API remains mock-only."""
        if type(controller) is not SimulationController or type(provider) is not FakeProvider or task != self._task:
            raise ContractError('foreign drain capture')
        controller._current(task, now, provider)
        if not provider.pause:
            raise ContractError('capture requires cooperative boundary')
        return self._capture(controller.store, task, now, root=root, allowed_paths=allowed_paths,
                             due_at=due_at, native_history_ref=native_history_ref, progress_ref=progress_ref,
                             next_action_ref=next_action_ref, criteria=criteria, data_classes=data_classes,
                             explicitly_authorized=explicitly_authorized)

    def capture_trial(self, store, task, now, **options):
        if task != self._task or not is_restart_trial(task):
            raise ContractError('foreign restart trial capture')
        return self._capture(store, task, now, **options)

    def capture_experimental(self, store, task, now, **options):
        if task != self._task or not is_experimental(task):
            raise ContractError('foreign experimental capture')
        return self._capture(store, task, now, due_at=None, **options)

    def _capture(self, store, task, now, *, root, allowed_paths, due_at, native_history_ref,
                 progress_ref, next_action_ref, criteria, data_classes, explicitly_authorized,
                 expected_manifest=None, deadline=None):
        from .capture import CaptureEvidence, ReceivedBoundary, capture_workspace
        self.expire(now)
        if self.status != DrainStatus.READY:
            raise ContractError('capture requires cooperative boundary')
        manifest=capture_workspace(root,allowed_paths,explicitly_authorized=explicitly_authorized,
                                   deadline=deadline, reject_ignored=expected_manifest is not None)
        if expected_manifest is not None and manifest != expected_manifest:
            raise ContractError('workspace changed before durable checkpoint')
        evidence=CaptureEvidence(task,self._started_at,self._deadline,self._operations,self._inventory_receipt,
                                 tuple(ReceivedBoundary(e,t) for e,t in self._events),now,manifest,
                                 native_history_ref,progress_ref,next_action_ref,criteria,data_classes)
        cp=evidence.checkpoint()
        from .portability import fingerprint
        event=SimulationController._event(task,Action.CHECKPOINT,now,checkpoint_ref=cp.checkpoint_id,
                                checkpoint_digest=fingerprint(cp),
                                wake_ref=None if is_experimental(task) else 'wake:'+fingerprint(cp))
        return store.apply(event,checkpoint=cp,due_at=due_at,capture=evidence)
