"""M4.4 task-fenced synthetic host events. No OS or provider I/O."""
from dataclasses import asdict, dataclass, replace
from enum import Enum
import secrets

from .codec import canonical, encode
from .eligibility import retry_delay
from .lifecycle import Action, ContractError, Event, State, Task, TERMINAL, _digest, _refs, reduce
from .portability import fingerprint
from .quota_recheck import QuotaCoordinator
from .reconciliation import RecoveryResult, assess
from .scheduler import _time
from .store import OfflineTaskStore, _key


class Kind(str, Enum):
    OFFLINE = 'offline'
    SLEEP = 'sleep'
    RESTART = 'restart'
    ONLINE = 'online'
    NATIVE_INTERVENTION = 'native-intervention'
    AUTHORITY_CHANGED = 'authority-changed'
    WORKSPACE_CHANGED = 'workspace-changed'
    CANCEL = 'cancel'
    COMPLETE = 'complete'


@dataclass(frozen=True, slots=True)
class HostEvent:
    task_digest: str
    at: int
    kind: Kind
    receipt_digest: str
    criteria: tuple[str,...] = ()

    def __post_init__(self):
        _digest(self.task_digest); _digest(self.receipt_digest); _time(self.at)
        if type(self.kind) is not Kind: raise ContractError('invalid host event')
        _refs(self.criteria)
        if self.criteria and self.kind!=Kind.COMPLETE:
            raise ContractError('unexpected completion criteria')


class HostLifecycle:
    def __init__(self,store):
        if type(store) is not OfflineTaskStore: raise ContractError('offline store required')
        self.store=store; self.quota=QuotaCoordinator(store)

    def handle(self,task,event,*,observation=None,root=None,explicitly_authorized=False,authority_current=None):
        if type(task) is not Task or type(event) is not HostEvent:
            raise ContractError('invalid host lifecycle input')
        encode(event)
        if type(authority_current) not in (bool,type(None)) or type(explicitly_authorized) is not bool:
            raise ContractError('invalid host authority assertion')
        key=_key(task); now=event.at; kind=event.kind
        with self.store._transaction():
            if self.store._load(key)!=task or event.task_digest!=fingerprint(task) or now<task.updated_at:
                raise ContractError('stale host event')
            if task.binding is None or not task.binding.provider.startswith('fake:'):
                raise ContractError('synthetic bound task required')
            if task.state in TERMINAL:
                return RecoveryResult(task,'terminal-task')
            def transition(action,reason,*,due=None,hold=False,check=None,fields=None):
                ev=Event(*key,task.revision,task.attempt,action,now,task.binding.binding_id,
                         task.ownership_epoch,binding=task.binding,**(fields or {}))
                new=reduce(task,ev)
                payload=canonical({'event':asdict(ev),'due_at':due,'host_event':asdict(event),
                                   'host_hold':hold,'recovery_reason':reason,
                                   'host_observation':asdict(observation) if observation is not None and kind==Kind.ONLINE else None,
                                   'authority_current':authority_current if kind==Kind.ONLINE else None})
                new=self.store._commit(task,new,'event',payload,due)
                if check is not None: self.quota._put(key,check)
                return RecoveryResult(new,reason,action)
            def block(reason): return transition(Action.BLOCK,reason)
            def defer(due,hold,reason,check=None):
                if due>=task.contract.expires_at: return block('deadline-before-next-check')
                return transition(Action.DEFER,reason,due=due,hold=hold,check=check,
                                  fields={'checkpoint_ref':task.checkpoint_ref,'wake_ref':'host:'+secrets.token_hex(32)})
            if kind==Kind.CANCEL:
                return transition(Action.CANCEL,'user-canceled')
            if task.state==State.BLOCKED:
                return RecoveryResult(task,'blocked-task')
            if kind==Kind.COMPLETE:
                if task.state!=State.RUNNING or set(event.criteria)!=set(task.contract.criteria):
                    raise ContractError('completion evidence insufficient')
                return transition(Action.COMPLETE,'completion-reported',fields={
                    'verified_criteria':event.criteria,'evidence_ref':'host:'+event.receipt_digest})
            if now>=task.contract.expires_at:
                return block('authorization-expired')
            if kind in (Kind.NATIVE_INTERVENTION,Kind.AUTHORITY_CHANGED,Kind.WORKSPACE_CHANGED):
                return block(kind.value)
            held=self.store._host_hold(task)
            if kind==Kind.ONLINE and not held:
                return RecoveryResult(task,'no-host-hold')
            if task.state!=State.WAITING:
                return block('interrupted-action-unreconciled')
            cp=self.store._checkpoint(task)
            if not cp.artifact_manifest_ref.startswith('capture:v1:'):
                return block('durable-capture-required')
            evidence=self.store._capture(task,cp)
            wake=self.store._row('SELECT * FROM wakes WHERE id=? AND retired_revision IS NULL',(task.wake_ref,))
            if wake is None: raise ContractError('missing host wake')
            check=self.quota._get(key)
            lease=self.quota.leases._get(key)
            if lease is not None and now<lease.acquired_at:
                raise ContractError('host event predates lease')
            if check is not None and check.checkpoint_digest!=task.checkpoint_digest:
                raise ContractError('host checkpoint mismatch')
            if kind==Kind.ONLINE:
                if authority_current is not True: return block('authority-unverified')
                if lease is not None or check is not None and check.pending is not None:
                    raise ContractError('inconsistent held state')
                plan=assess(task,evidence,wake,observation,now,root=root,
                            explicitly_authorized=explicitly_authorized,quota_ready=False)
                if plan.action==Action.BLOCK: return block(plan.reason)
                if plan.action is not None: raise ContractError('unexpected host recovery action')
                return defer(max(now,wake['due_at']),False,'host-revalidated',check)
            if held:
                return RecoveryResult(task,'host-already-held')
            due=max(now,wake['due_at'])
            if check is not None:
                if check.pending is not None:
                    if check.pending.lease!=lease:
                        return block('interrupted-probe-ownership-unverified')
                    if check.attempts>=check.policy.retry.max_attempts:
                        return block('retry-budget-exhausted')
                    due=max(due,now+retry_delay(check.policy.retry,check.checkpoint_digest,check.attempts),
                            check.pending.started_at+check.policy.min_poll_interval)
                    check=replace(check,pending=None)
            if lease is not None and lease.issued_at is not None:
                return block('launch-outcome-uncertain')
            return defer(due,True,'host-'+kind.value,check)
