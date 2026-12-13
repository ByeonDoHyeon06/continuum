"""M4.2 synthetic pre-dispatch leases and one-shot launch candidates."""
from dataclasses import asdict, dataclass, replace
import secrets

from .codec import canonical, decode, encode
from .handoff import NativeContinuation, native_continuation
from .lifecycle import Action, ContractError, Event, State, _digest, is_experimental, is_restart_trial
from .portability import fingerprint
from .reconciliation import HostObservation, RecoveryResult, assess
from .scheduler import PullScheduler, WakeTicket, _time
from .store import OfflineTaskStore, _hash, _key

MAX_LEASE_SECONDS = 120


@dataclass(frozen=True, slots=True)
class Lease:
    ticket: WakeTicket
    token: str
    session_digest: str
    acquired_at: int
    expires_at: int
    issued_at: int | None = None
    command_digest: str | None = None

    def __post_init__(self):
        if type(self.ticket) is not WakeTicket: raise ContractError('invalid lease ticket')
        _digest(self.token); _digest(self.session_digest)
        _time(self.acquired_at); _time(self.expires_at)
        if not self.ticket.due_at<=self.acquired_at<self.expires_at<=self.ticket.expires_at or self.expires_at-self.acquired_at>MAX_LEASE_SECONDS:
            raise ContractError('invalid lease interval')
        if (self.issued_at is None)!=(self.command_digest is None):
            raise ContractError('incomplete issued lease')
        if self.issued_at is not None:
            _time(self.issued_at); _digest(self.command_digest)
            if not self.acquired_at<=self.issued_at<self.expires_at:
                raise ContractError('invalid issue time')


@dataclass(frozen=True, slots=True)
class LaunchCandidate:
    token: str
    continuation: NativeContinuation
    resuming_digest: str
    issued_at: int


@dataclass(frozen=True, slots=True)
class LaunchReceipt:
    command_digest: str
    observation: HostObservation

    def __post_init__(self):
        _digest(self.command_digest)
        if type(self.observation) is not HostObservation:
            raise ContractError('invalid launch receipt')


@dataclass(frozen=True, slots=True)
class IssueResult:
    task: object
    reason: str
    candidate: LaunchCandidate | None = None


class LeaseCoordinator:
    """One local fake-worker coordinator; never sends a host request."""
    def __init__(self,store,*,restart_trial=False,observation_only=False):
        if type(store) is not OfflineTaskStore: raise ContractError('offline store required')
        self.store=store; self.scheduler=PullScheduler(
            store, restart_trial=restart_trial, observation_only=observation_only)
        self.observation_only = observation_only
        self.restart_trial=restart_trial

    @staticmethod
    def _key(ticket): return ticket.task_id,ticket.generation

    @staticmethod
    def _session(task):
        b=task.binding
        return _hash(canonical([b.provider,b.account_ref,b.session_id]))

    def _read(self,row):
        if row is None: return None
        if _hash(row['payload'])!=row['digest']: raise ContractError('corrupt lease')
        value=decode(Lease,row['payload'])
        if (*self._key(value.ticket),value.session_digest)!=(row['task_id'],row['generation'],row['session_digest']):
            raise ContractError('lease identity mismatch')
        return value

    def _get(self,key):
        return self._read(self.store._row('SELECT * FROM leases WHERE task_id=? AND generation=?',key))

    def _write(self,lease):
        raw=encode(lease)
        self.store.db.execute('INSERT INTO leases VALUES(?,?,?,?,?)',(*self._key(lease.ticket),lease.session_digest,raw,_hash(raw)))

    def current(self,task_id,generation):
        with self.store._transaction(False):
            return self._get((task_id,generation))

    def claim(self,ticket,now,*,ttl=30):
        _time(now); _time(ttl)
        if type(ticket) is not WakeTicket or not 1<=ttl<=MAX_LEASE_SECONDS:
            raise ContractError('invalid lease claim')
        key=self._key(ticket)
        with self.store._transaction():
            if self.store._row('SELECT 1 FROM quota_checks WHERE task_id=? AND generation=?',key) is not None:
                raise ContractError('managed quota check requires coordinated claim')
            return self._claim(ticket,now,ttl)

    def _claim(self,ticket,now,ttl):
        key=self._key(ticket)
        if self.store._row('SELECT 1 FROM tasks WHERE task_id=? AND generation=?',key) is None: return None
        task=self.store._load(key)
        current,_=self.scheduler._entry(task,now)
        if current!=ticket or now<ticket.due_at: return None
        session=self._session(task)
        prior=self._get(key)
        if prior is not None:
            if prior.ticket!=ticket or prior.session_digest!=session: raise ContractError('stale durable lease')
            if prior.issued_at is not None or now<prior.expires_at: return None
        other=self._read(self.store._row('SELECT * FROM leases WHERE session_digest=?',(session,)))
        if other is not None:
            if other.issued_at is not None or now<other.expires_at: return None
            self.store.db.execute('DELETE FROM leases WHERE task_id=? AND generation=?',self._key(other.ticket))
        lease=Lease(ticket,secrets.token_hex(32),session,now,min(now+ttl,ticket.expires_at))
        self._write(lease)
        return lease

    def _require(self,lease):
        if self.observation_only:
            raise ContractError('read-only leases cannot dispatch or resolve a model command')
        if type(lease) is not Lease: raise ContractError('invalid lease')
        key=self._key(lease.ticket)
        if self._get(key)!=lease: raise ContractError('stale lease')
        task = self.store._load(key)
        if is_experimental(task) or self.restart_trial != is_restart_trial(task):
            raise ContractError('lease is outside this recovery lane')
        return task

    def _evidence(self,task):
        cp=self.store._checkpoint(task)
        if not cp.artifact_manifest_ref.startswith('capture:v1:'): raise ContractError('durable capture required')
        return self.store._capture(task,cp)

    def _transition(self,task,action,now,reason,observation,extra,**fields):
        from .lifecycle import reduce
        event=Event(*_key(task),task.revision,task.attempt,action,now,task.binding.binding_id,
                    task.ownership_epoch,binding=task.binding,**fields)
        new=reduce(task,event)
        payload=canonical({'event':asdict(event),'due_at':None,'recovery_reason':reason,
                           'host_observation':asdict(observation) if observation is not None else None,**extra})
        return self.store._commit(task,new,'event',payload)

    def issue(self,lease,now,*,observation=None,root=None,explicitly_authorized=False,quota_ready=None):
        if self.restart_trial:
            raise ContractError('use the approved trial signal lane')
        return self._admit(lease,now,observation=observation,root=root,
                           explicitly_authorized=explicitly_authorized,quota_ready=quota_ready)

    def issue_trial(self,lease,now,*,observation,root):
        if not self.restart_trial:
            raise ContractError('restart trial lane required')
        return self._admit(lease,now,observation=observation,root=root,
                           explicitly_authorized=True,quota_ready=None)

    def _admit(self,lease,now,*,observation,root,explicitly_authorized,quota_ready):
        _time(now)
        with self.store._transaction():
            if type(lease) is not Lease:
                raise ContractError('invalid lease')
            if self.store._row('SELECT 1 FROM quota_checks WHERE task_id=? AND generation=?',self._key(lease.ticket)) is not None:
                raise ContractError('managed quota check requires fresh observation')
            return self._issue(lease,now,observation=observation,root=root,explicitly_authorized=explicitly_authorized,quota_ready=quota_ready)

    def _issue(self,lease,now,*,observation,root,explicitly_authorized,quota_ready,quota_evidence=None):
        task=self._require(lease)
        if lease.issued_at is not None or not lease.acquired_at<=now<lease.expires_at:
            raise ContractError('lease unavailable for issue')
        current,_=self.scheduler._entry(task,now)
        if current!=lease.ticket or self._session(task)!=lease.session_digest:
            raise ContractError('lease task mismatch')
        evidence=self._evidence(task)
        wake=self.store._row('SELECT * FROM wakes WHERE id=? AND retired_revision IS NULL',(task.wake_ref,))
        plan=assess(task,evidence,wake,observation,now,root=root,
                    explicitly_authorized=explicitly_authorized,quota_ready=quota_ready,trial_signal=self.restart_trial)
        if plan.action is None: return IssueResult(task,plan.reason)
        if plan.action==Action.BLOCK:
            new=self._transition(task,Action.BLOCK,now,plan.reason,observation,{'lease_token':lease.token})
            return IssueResult(new,plan.reason)
        action = Action.TRIAL_WAKE if self.restart_trial else Action.WAKE
        if plan.action != action: raise ContractError('unexpected issue action')
        from .lifecycle import reduce
        cont=native_continuation(task,evidence,now,restart_trial=self.restart_trial)
        fields = {'wake_ref': task.wake_ref, 'quota_ready': not self.restart_trial}
        if self.restart_trial:
            fields['evidence_ref'] = task.contract.authorization_ref
        event=Event(*_key(task),task.revision,task.attempt,action,now,task.binding.binding_id,
                    task.ownership_epoch,binding=task.binding,**fields)
        candidate=LaunchCandidate(lease.token,cont,fingerprint(reduce(task,event)),now)
        digest=fingerprint(candidate)
        new=self._transition(task,action,now,plan.reason,observation,
                             {'lease_token':lease.token,'command_digest':digest,**(quota_evidence or {})},**fields)
        if fingerprint(new)!=candidate.resuming_digest: raise ContractError('candidate mismatch')
        self._write(replace(lease,issued_at=now,command_digest=digest))
        return IssueResult(new,plan.reason,candidate)

    def resolve(self,lease,now,*,receipt=None,root=None,explicitly_authorized=False):
        """Confirm existing synthetic launch or block ambiguity; never reissue."""
        _time(now)
        with self.store._transaction():
            task=self._require(lease)
            if lease.issued_at is None or now<lease.issued_at or task.state!=State.RESUMING:
                raise ContractError('no issued candidate')
            if (task.revision!=lease.ticket.revision+1 or task.attempt!=lease.ticket.attempt+1 or
                    task.ownership_epoch!=lease.ticket.epoch or task.binding.binding_id!=lease.ticket.binding_id or
                    task.checkpoint_digest!=lease.ticket.checkpoint_digest or self._session(task)!=lease.session_digest):
                raise ContractError('issued lineage mismatch')
            row=self.store._row('SELECT payload FROM journal WHERE task_id=? AND generation=? AND revision=?',(*_key(task),task.revision))
            import json
            payload=json.loads(row['payload'])
            if payload.get('command_digest')!=lease.command_digest or payload.get('lease_token')!=lease.token:
                raise ContractError('issued journal mismatch')
            if receipt is not None:
                if type(receipt) is not LaunchReceipt or receipt.command_digest!=lease.command_digest:
                    raise ContractError('foreign launch receipt')
                observation=receipt.observation
            else: observation=None
            plan=assess(task,self._evidence(task),None,observation,now,root=root,
                        explicitly_authorized=explicitly_authorized,trial_signal=self.restart_trial)
            if plan.action not in (Action.LAUNCHED,Action.BLOCK):
                raise ContractError('unexpected launch resolution')
            fields={'evidence_ref':'reconciled:'+observation.launch_digest} if plan.action==Action.LAUNCHED else {}
            new=self._transition(task,plan.action,now,plan.reason,observation,
                                 {'lease_token':lease.token,'command_digest':lease.command_digest},**fields)
            return RecoveryResult(new,plan.reason,plan.action)
