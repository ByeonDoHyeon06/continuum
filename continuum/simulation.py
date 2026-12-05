"""M1.4 simulation only. No real host, inference, subprocess, or scheduler."""
from dataclasses import dataclass
from hashlib import sha256
import json

from .lifecycle import (Action, Capabilities, ContractError, Event, ExecutionBinding,
                        RequestContract, State, Support, Task, _integer)
from .portability import CriterionEvidence, PortableCheckpoint, TransferIntent, fingerprint
from .store import OfflineTaskStore


def _synthetic_ref(task, label):
    raw = json.dumps([task.contract.task_id, task.contract.generation, task.ownership_epoch,
                      task.revision, label], separators=(',', ':'), ensure_ascii=True)
    return 'sim:' + sha256(raw.encode('ascii')).hexdigest()


@dataclass(frozen=True, slots=True)
class FakeProvider:
    name: str
    observe: bool = True
    pause: bool = True
    resume: bool = True
    transfer: bool = True

    def __post_init__(self):
        if type(self.name) is not str or not self.name.startswith('fake:') or not self.name[5:].strip() or len(self.name) > 128:
            raise ContractError('simulation provider must use fake namespace')
        if any(type(v) is not bool for v in (self.observe, self.pause, self.resume, self.transfer)):
            raise ContractError('invalid simulation capabilities')

    @property
    def capabilities(self):
        def support(enabled):
            return Support.MOCKED if enabled else Support.UNSUPPORTED
        return Capabilities(observation=support(self.observe), safe_pause=support(self.pause),
                            exact_resume=support(self.resume), scheduler=Support.UNSUPPORTED,
                            completion=Support.MOCKED)

    def check_binding(self, binding):
        if not isinstance(binding, ExecutionBinding) or binding.provider != self.name:
            raise ContractError('simulation provider does not own this binding')


@dataclass(frozen=True, slots=True)
class StepResult:
    disposition: str  # advanced, waiting, manual
    task: Task
    reason: str


class SimulationController:
    """Typed, deterministic scenario driver; never authenticates real consent.

    Each method accepts a snapshot or a fresh contract. Real adapters cannot be
    injected. A result describes persisted mock state, not permission to run I/O.
    """
    def __init__(self, store: OfflineTaskStore):
        self.store = store

    @staticmethod
    def _provider(provider):
        if type(provider) is not FakeProvider:
            raise ContractError('only FakeProvider is accepted')
        return provider

    def _current(self, task, at, provider=None):
        _integer(at)
        if not isinstance(task, Task) or at < task.updated_at:
            raise ContractError('invalid simulation snapshot or time')
        current = self.store.get(task.contract.task_id, task.contract.generation)
        if current != task:
            raise ContractError('stale simulation snapshot')
        if task.binding is not None and not task.binding.provider.startswith('fake:'):
            raise ContractError('live binding not allowed in simulation')
        if provider is not None:
            self._provider(provider).check_binding(task.binding)
        return current

    @staticmethod
    def _event(task, action, at, **fields):
        return Event(task.contract.task_id, task.contract.generation, task.revision,
                     task.attempt, action, at, task.binding.binding_id if task.binding else None,
                     task.ownership_epoch, binding=task.binding, **fields)

    def activate(self, provider, contract: RequestContract, binding: ExecutionBinding, at, *, explicit_opt_in):
        if explicit_opt_in is not True:
            raise ContractError('explicit simulation opt-in required')
        self._provider(provider).check_binding(binding)
        return self.store.register(contract, binding, at)

    def start(self, provider, task, at):
        self._current(task, at, provider)
        return self.store.apply(self._event(task, Action.START, at))

    def turn_ended(self, provider, task, at):
        self._current(task, at, provider)
        return self.store.apply(self._event(task, Action.TURN_ENDED, at))

    def drain(self, provider, task, at):
        self._current(task, at, provider)
        if task.state != State.RUNNING:
            raise ContractError('only a running simulation may drain')
        if not provider.pause:
            return StepResult('manual', task, 'safe-pause-unsupported')
        return StepResult('advanced', self.store.apply(self._event(task, Action.DRAIN, at)), 'draining')

    def checkpoint(self, provider, task, at, *, due_at, passed_criteria=(), data_classes=(), unresolved_operations=()):
        self._current(task, at, provider)
        if task.state != State.DRAINING or not provider.pause:
            raise ContractError('safe simulation drain required')
        if type(passed_criteria) is not tuple or not set(passed_criteria) <= set(task.contract.criteria):
            raise ContractError('unknown simulation criterion')
        if unresolved_operations:
            return StepResult('manual', self.store.apply(self._event(task, Action.BLOCK, at)), 'unresolved-operations')
        c, b = task.contract, task.binding
        cp = PortableCheckpoint(_synthetic_ref(task, 'checkpoint'), c.task_id, c.generation,
                                c.request_digest, c.scope_digest, b.binding_id, b.ownership_epoch,
                                _synthetic_ref(task, 'manifest'), sha256(b'synthetic-manifest').hexdigest(), at,
                                tuple(CriterionEvidence(x, 'passed', _synthetic_ref(task, 'criterion:' + x))
                                      if x in passed_criteria else CriterionEvidence(x, 'unknown') for x in c.criteria),
                                _synthetic_ref(task, 'progress'), _synthetic_ref(task, 'next'), (), (), (), data_classes)
        event = self._event(task, Action.CHECKPOINT, at, checkpoint_ref=cp.checkpoint_id,
                            checkpoint_digest=fingerprint(cp), wake_ref=_synthetic_ref(task, 'wake'))
        result = self.store.apply(event, checkpoint=cp, due_at=due_at)
        return StepResult('advanced', result, 'checkpoint-saved')

    def begin_resume(self, provider, task, at, *, quota_ready):
        self._current(task, at, provider)
        if task.state != State.WAITING or type(quota_ready) not in (bool, type(None)):
            raise ContractError('invalid simulation resume request')
        if not provider.observe or not provider.resume:
            return StepResult('manual', task, 'resume-capability-unsupported')
        if quota_ready is not True:
            return StepResult('waiting', task, 'quota-unknown-or-unavailable')
        wake = self.store.pending_wake(task.contract.task_id, task.contract.generation)
        if wake is None or at < wake['due_at']:
            return StepResult('waiting', task, 'wake-not-due')
        result = self.store.apply(self._event(task, Action.WAKE, at, wake_ref=task.wake_ref, quota_ready=True))
        return StepResult('advanced', result, 'resume-candidate')

    def launched(self, provider, task, at):
        self._current(task, at, provider)
        return self.store.apply(self._event(task, Action.LAUNCHED, at, evidence_ref=_synthetic_ref(task, 'launch')))

    def complete(self, provider, task, at, *, passed_criteria):
        self._current(task, at, provider)
        if type(passed_criteria) is not tuple or len(passed_criteria) != len(task.contract.criteria) or set(passed_criteria) != set(task.contract.criteria):
            raise ContractError('all original simulation criteria must pass')
        return self.store.apply(self._event(task, Action.COMPLETE, at, verified_criteria=passed_criteria,
                                            evidence_ref=_synthetic_ref(task, 'completion')))

    def stop(self, task, at, *, action):
        self._current(task, at)
        if action not in (Action.CANCEL, Action.BLOCK, Action.SUPERSEDE):
            raise ContractError('invalid simulation stop action')
        # For a pending transfer, no binding remains; only a synthetic transfer
        # history with a fake source may be stopped by this controller.
        if task.binding is None:
            history = self.store.history(task.contract.task_id, task.contract.generation)
            initial = json.loads(history[0]['payload'])['binding']['provider']
            if not initial.startswith('fake:'):
                raise ContractError('live binding history not allowed in simulation')
        return self.store.apply(self._event(task, action, at))

    def prepare_transfer(self, source, destination, task, intent: TransferIntent, at, *, explicit_approval):
        self._current(task, at, source)
        self._provider(destination)
        if explicit_approval is not True or not source.pause or not source.transfer or not destination.transfer:
            raise ContractError('explicit supported simulation transfer required')
        if not isinstance(intent, TransferIntent) or intent.destination_provider != destination.name or (intent.task_id, intent.generation, intent.source_revision, intent.source_binding_id, intent.source_epoch) != (task.contract.task_id, task.contract.generation, task.revision, task.binding.binding_id, task.ownership_epoch):
            raise ContractError('transfer intent does not match simulation snapshot')
        return self.store.prepare(intent, at, source_quiescence_ref=_synthetic_ref(task, 'source-stopped'),
                                  native_stop_ref=_synthetic_ref(task, 'native-stop'),
                                  workspace_verified_ref=_synthetic_ref(task, 'workspace'))

    def bind_destination(self, destination, task, binding, at, *, quota_ready):
        self._current(task, at)
        self._provider(destination).check_binding(binding)
        if task.state != State.TRANSFERRING or not destination.transfer or not destination.observe or quota_ready is not True:
            raise ContractError('destination simulation not eligible')
        history = self.store.history(task.contract.task_id, task.contract.generation)
        if not json.loads(history[0]['payload'])['binding']['provider'].startswith('fake:'):
            raise ContractError('live binding history not allowed in simulation')
        return self.store.bind(task.contract.task_id, task.contract.generation, task.last_transfer_ref,
                               task.revision, binding, at, session_receipt_ref=_synthetic_ref(task, 'destination-session'),
                               artifact_verified_ref=_synthetic_ref(task, 'artifact-verified'), quota_ready=True)
