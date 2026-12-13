"""M4.1 read-only pull scheduler; SQLite wake intents are authoritative."""
from dataclasses import dataclass

from .lifecycle import ContractError, State, _digest, _integer, _ref, is_experimental, is_restart_trial
from .portability import fingerprint
from .store import OfflineTaskStore, _key

MAX_TASKS = 4096
MAX_REGISTRATIONS = 8192


def _time(value):
    _integer(value)
    if value >= 2**63:
        raise ContractError('scheduler time out of range')


@dataclass(frozen=True, slots=True)
class WakeTicket:
    task_id: str
    generation: int
    revision: int
    attempt: int
    epoch: int
    binding_id: str
    checkpoint_digest: str
    task_digest: str
    wake_id: str
    due_at: int
    expires_at: int

    def __post_init__(self):
        for v in (self.task_id,self.binding_id,self.wake_id): _ref(v)
        for v in (self.generation,self.revision,self.attempt,self.epoch): _time(v)
        if not self.generation or not self.epoch:
            raise ContractError('invalid scheduler fence')
        _digest(self.checkpoint_digest); _digest(self.task_digest)
        _time(self.due_at); _time(self.expires_at)
        if self.due_at>=self.expires_at:
            raise ContractError('invalid scheduler deadline')


@dataclass(frozen=True, slots=True)
class Exclusion:
    task_id: str
    generation: int
    reason: str


def _order(t):
    return t.due_at,t.task_id,t.generation,t.wake_id


@dataclass(frozen=True, slots=True)
class Schedule:
    observed_at: int
    due: tuple[WakeTicket,...]
    future: tuple[WakeTicket,...]
    excluded: tuple[Exclusion,...]

    @property
    def tickets(self):
        return self.due+self.future

    @property
    def next_due_at(self):
        return self.tickets[0].due_at if self.tickets else None


@dataclass(frozen=True, slots=True)
class RegistrationDiff:
    desired: Schedule
    add: tuple[WakeTicket,...]
    remove: tuple[WakeTicket,...]
    retain: tuple[WakeTicket,...]


class PullScheduler:
    """Explicitly polled offline backend; no timers, leases or host invocation."""
    def __init__(self, store, *, restart_trial=False, observation_only=False):
        if type(store) is not OfflineTaskStore or type(restart_trial) is not bool:
            raise ContractError('offline store required')
        if type(observation_only) is not bool or observation_only and restart_trial:
            raise ContractError('invalid scheduler projection lane')
        self.store=store; self.restart_trial=restart_trial
        self.observation_only = observation_only

    def _entry(self,task,now):
        if task.state!=State.WAITING:
            return None,None
        def exclude(reason):
            return None,Exclusion(*_key(task),reason)
        if is_experimental(task):
            if not self.observation_only or task.wake_ref is None:
                return exclude('experimental-manual-recovery-only')
            if now < task.updated_at:
                return exclude('clock-regressed')
            grant = self.store._read_grant(task)
            if now >= grant['expires_at']:
                return exclude('read-authorization-expired')
            row = self.store._row('SELECT due_at FROM wakes WHERE id=? AND retired_revision IS NULL', (task.wake_ref,))
            if row is None:
                raise ContractError('missing observation wake')
            return WakeTicket(*_key(task), task.revision, task.attempt, task.ownership_epoch,
                              task.binding.binding_id, task.checkpoint_digest, fingerprint(task),
                              task.wake_ref, row['due_at'], grant['expires_at']), None
        if self.observation_only:
            return exclude('outside-observation-lane')
        if task.wake_ref is None:
            raise ContractError('waiting task without wake')
        if now<task.updated_at: return exclude('clock-regressed')
        if now>=task.contract.expires_at: return exclude('authorization-expired')
        if self.store._host_hold(task): return exclude('host-unavailable')
        if task.attempt>=task.contract.max_attempts: return exclude('attempt-budget-exhausted')
        if self.restart_trial:
            if not is_restart_trial(task):
                return exclude('outside-restart-trial')
        elif not task.binding.provider.startswith('fake:') or not task.binding.provider[5:].strip():
            return exclude('non-synthetic-provider')
        cp=self.store._checkpoint(task)
        if not cp.artifact_manifest_ref.startswith('capture:v1:'):
            return exclude('durable-capture-required')
        source=self.store._capture(task,cp).source
        if (task.binding!=source.binding or task.contract!=source.contract or
                task.ownership_epoch!=source.ownership_epoch or task.attempt!=source.attempt):
            return exclude('capture-lineage-mismatch')
        row=self.store._row('SELECT * FROM wakes WHERE id=? AND retired_revision IS NULL',(task.wake_ref,))
        if row is None: raise ContractError('missing scheduler wake')
        return WakeTicket(*_key(task),task.revision,task.attempt,task.ownership_epoch,
                          task.binding.binding_id,task.checkpoint_digest,fingerprint(task),
                          task.wake_ref,row['due_at'],task.contract.expires_at),None

    def snapshot(self,now):
        _time(now)
        tickets=[]; excluded=[]; expected_wakes=0
        with self.store._transaction(False):
            keys=self.store.db.execute('SELECT task_id,generation FROM tasks ORDER BY task_id,generation LIMIT ?', (MAX_TASKS+1,)).fetchall()
            if len(keys)>MAX_TASKS: raise ContractError('scheduler inventory bound exceeded')
            for key in keys:
                task=self.store._load(tuple(key))
                expected_wakes+=task.wake_ref is not None
                ticket,reason=self._entry(task,now)
                if ticket is not None: tickets.append(ticket)
                if reason is not None: excluded.append(reason)
            actual=self.store.db.execute('SELECT COUNT(*) FROM wakes WHERE retired_revision IS NULL').fetchone()[0]
            if actual!=expected_wakes: raise ContractError('inconsistent wake inventory')
        ordered=sorted(tickets,key=_order)
        return Schedule(now,tuple(t for t in ordered if t.due_at<=now),
                        tuple(t for t in ordered if t.due_at>now),tuple(excluded))

    def reconcile(self,registrations,now):
        """Return a disposable projection diff; never mutate the durable outbox."""
        if type(registrations) is not tuple or len(registrations)>MAX_REGISTRATIONS or any(type(t) is not WakeTicket for t in registrations):
            raise ContractError('invalid registration inventory')
        desired=self.snapshot(now)
        wanted=set(desired.tickets); retained=set(); removed=[]
        for ticket in registrations:
            if ticket in wanted and ticket not in retained:
                retained.add(ticket)
            else:
                removed.append(ticket)
        return RegistrationDiff(desired,tuple(t for t in desired.tickets if t not in retained),
                                tuple(removed),tuple(t for t in desired.tickets if t in retained))

    def validate(self,ticket,now):
        """Return a current due snapshot or None. Not an exclusive claim."""
        _time(now)
        if type(ticket) is not WakeTicket: raise ContractError('invalid wake ticket')
        with self.store._transaction(False):
            key=ticket.task_id,ticket.generation
            if self.store._row('SELECT 1 FROM tasks WHERE task_id=? AND generation=?',key) is None:
                return None
            task=self.store._load(key)
            current,_=self._entry(task,now)
            if current!=ticket or now<ticket.due_at:
                return None
            return task


class ProjectionCache:
    """Disposable synthetic registration backend; replace from durable snapshot."""
    def __init__(self):
        self.registrations=()

    def refresh(self,scheduler,now):
        if type(scheduler) is not PullScheduler: raise ContractError('invalid scheduler')
        diff=scheduler.reconcile(self.registrations,now)
        self.registrations=diff.desired.tickets
        return diff
