"""M4.3 bounded durable synthetic quota probes; no provider I/O."""
from dataclasses import asdict, dataclass, replace
from fractions import Fraction
import secrets

from .baseline import BaselineConfig, evaluate_baseline
from .codec import canonical, decode, encode
from .eligibility import Failure, RetryConfig, retry_delay
from .lease import Lease, LeaseCoordinator, MAX_LEASE_SECONDS, IssueResult
from .lifecycle import Action, ContractError, Event, State, Support, Task, _digest, reduce
from .portability import fingerprint
from .reserve import Decision, WindowCost
from .scheduler import WakeTicket, _time
from .store import OfflineTaskStore, _hash, _key
from .usage import QuotaScope, UsageSnapshot, ObservationBuffer, quantity, timestamp


def rational(value):
    if type(value) is not str or len(value)>40: raise ContractError('invalid quota cost')
    try: number=quantity(Fraction(value))
    except (ValueError,ZeroDivisionError) as e: raise ContractError('invalid quota cost') from e
    if str(number)!=value: raise ContractError('noncanonical quota cost')
    return number


@dataclass(frozen=True, slots=True)
class Rule:
    window_id: str
    unit: str
    handoff: str
    boundary: str
    next_operation: str

    def __post_init__(self): self.cost()

    def cost(self):
        return WindowCost(self.window_id,self.unit,rational(self.handoff),rational(self.boundary),rational(self.next_operation))


@dataclass(frozen=True, slots=True)
class QuotaPolicy:
    scope: QuotaScope
    rules: tuple[Rule,...]
    fraction: str = '3/20'
    retry: RetryConfig = RetryConfig()
    max_age: int = 60
    min_poll_interval: int = 10

    def __post_init__(self):
        if (type(self.scope) is not QuotaScope or not self.scope.provider.startswith('fake:')
                or type(self.rules) is not tuple or not 1<=len(self.rules)<=64
                or any(type(r) is not Rule for r in self.rules) or len({r.window_id for r in self.rules})!=len(self.rules)
                or type(self.retry) is not RetryConfig):
            raise ContractError('invalid synthetic quota policy')
        BaselineConfig(rational(self.fraction))
        for x in (self.max_age,self.min_poll_interval):
            timestamp(x)
            if not 1<=x<=86400: raise ContractError('invalid observation interval')


@dataclass(frozen=True, slots=True)
class Probe:
    lease: Lease
    ordinal: int
    started_at: int
    expires_at: int

    def __post_init__(self):
        if type(self.lease) is not Lease or self.lease.issued_at is not None:
            raise ContractError('invalid probe lease')
        for v in (self.ordinal,self.started_at,self.expires_at): _time(v)
        if not 1<=self.ordinal<=64 or not self.started_at==self.lease.acquired_at<self.expires_at==self.lease.expires_at:
            raise ContractError('invalid probe interval')


@dataclass(frozen=True, slots=True)
class Check:
    checkpoint_digest: str
    policy: QuotaPolicy
    attempts: int
    pending: Probe | None

    def __post_init__(self):
        _digest(self.checkpoint_digest)
        if type(self.policy) is not QuotaPolicy or type(self.attempts) is not int or not 1<=self.attempts<=self.policy.retry.max_attempts:
            raise ContractError('invalid check state')
        if self.pending is not None and (type(self.pending) is not Probe or self.pending.ordinal!=self.attempts or self.pending.lease.ticket.checkpoint_digest!=self.checkpoint_digest):
            raise ContractError('invalid pending probe')


def snapshot_digest(snapshot):
    rows=[]
    for w in sorted(snapshot.windows,key=lambda x:x.window_id):
        row=asdict(w)
        for k in ('remaining','capacity','error'):
            row[k]=str(row[k]) if row[k] is not None else None
        rows.append(row)
    return _hash(canonical({'scope':asdict(snapshot.scope),'received_at':snapshot.received_at,
                            'support':snapshot.support.value,'coverage_complete':snapshot.coverage_complete,'windows':rows}))


class QuotaCoordinator:
    def __init__(self,store):
        if type(store) is not OfflineTaskStore: raise ContractError('offline store required')
        self.store=store; self.leases=LeaseCoordinator(store)

    def _get(self,key):
        row=self.store._row('SELECT * FROM quota_checks WHERE task_id=? AND generation=?',key)
        if row is None: return None
        if _hash(row['payload'])!=row['digest']: raise ContractError('corrupt quota check')
        check=decode(Check,row['payload'])
        if check.pending is not None and self.leases._key(check.pending.lease.ticket)!=key:
            raise ContractError('probe identity mismatch')
        return check

    def _put(self,key,check):
        raw=encode(check)
        self.store.db.execute('INSERT INTO quota_checks VALUES(?,?,?,?) ON CONFLICT(task_id,generation) DO UPDATE SET payload=excluded.payload,digest=excluded.digest',(*key,raw,_hash(raw)))

    def current(self,task_id,generation):
        with self.store._transaction(False): return self._get((task_id,generation))

    def begin(self,ticket,policy,now):
        _time(now)
        if type(ticket) is not WakeTicket or type(policy) is not QuotaPolicy:
            raise ContractError('invalid probe request')
        encode(policy)
        key=self.leases._key(ticket)
        with self.store._transaction():
            if self.store._row('SELECT 1 FROM tasks WHERE task_id=? AND generation=?',key) is None: return None
            task=self.store._load(key)
            current,_=self.leases.scheduler._entry(task,now)
            if current!=ticket or now<ticket.due_at: return None
            b=task.binding
            if (policy.scope.provider,policy.scope.account_ref,policy.scope.model_ref)!=(b.provider,b.account_ref,b.config_fingerprint):
                raise ContractError('quota scope does not match binding')
            prior=self._get(key)
            if prior is not None:
                if prior.checkpoint_digest!=task.checkpoint_digest or prior.policy!=policy:
                    raise ContractError('quota policy or checkpoint changed')
                if prior.pending is not None: return None
                if prior.attempts>=policy.retry.max_attempts: raise ContractError('quota budget exhausted')
            lease=self.leases._claim(ticket,now,min(MAX_LEASE_SECONDS,policy.retry.probe_timeout))
            if lease is None: return None
            probe=Probe(lease,(prior.attempts if prior else 0)+1,now,lease.expires_at)
            self._put(key,Check(task.checkpoint_digest,policy,probe.ordinal,probe))
            return probe

    def resolve(self,probe,now,*,snapshot=None,failure=None,retry_after=None,observation=None,root=None,explicitly_authorized=False):
        _time(now)
        if type(probe) is not Probe or failure is not None and type(failure) is not Failure:
            raise ContractError('invalid probe response')
        if retry_after is not None:
            _time(retry_after)
            if failure not in (Failure.TRANSPORT,Failure.QUOTA): raise ContractError('retry-after requires transient failure')
        key=self.leases._key(probe.lease.ticket)
        with self.store._transaction():
            check=self._get(key)
            if check is None or check.pending!=probe: raise ContractError('stale probe')
            task=self.leases._require(probe.lease)
            if now<probe.started_at or task.state!=State.WAITING or fingerprint(task)!=probe.lease.ticket.task_digest:
                raise ContractError('stale probe task')
            policy=check.policy
            if snapshot is not None and (type(snapshot) is not UsageSnapshot or snapshot.scope!=policy.scope):
                raise ContractError('foreign quota response')
            proof={'policy_digest':fingerprint(policy),'probe_token':probe.lease.token,'attempt':probe.ordinal,
                   'started_at':probe.started_at,'resolved_at':now,'snapshot_digest':None}
            reason='fresh-observation-required'; hint=retry_after or 0; fatal=False
            if now>=task.contract.expires_at:
                reason='deadline-expired'; fatal=True
            elif failure in (Failure.AUTHENTICATION,Failure.APPROVAL,Failure.UNSUPPORTED,Failure.PERMANENT):
                reason=failure.value; fatal=True
            elif now>=probe.expires_at:
                reason='probe-timeout'
            elif snapshot is not None and snapshot.support in (Support.UNSUPPORTED,Support.VERIFIED):
                reason='observation-unsupported'; fatal=True
            elif snapshot is not None and probe.started_at<=snapshot.received_at<=now and all(w.measured_at>=probe.started_at for w in snapshot.windows):
                buffer=ObservationBuffer(policy.scope,tuple(r.window_id for r in policy.rules),max_age=policy.max_age,min_poll_interval=policy.min_poll_interval)
                buffer.ingest(snapshot)
                decision=evaluate_baseline(buffer,tuple(r.cost() for r in policy.rules),now,BaselineConfig(rational(policy.fraction)))
                proof['snapshot_digest']=snapshot_digest(snapshot)
                if 'cost-unit-mismatch' in decision.reasons:
                    reason='cost-unit-mismatch'; fatal=True
                elif decision.decision==Decision.ALLOW and failure is None:
                    result=self.leases._issue(probe.lease,now,observation=observation,root=root,
                        explicitly_authorized=explicitly_authorized,quota_ready=True,quota_evidence={'quota_check':proof})
                    if result.candidate is None and result.task.state==State.WAITING:
                        raise ContractError('eligible probe did not resolve wake')
                    return result
                else:
                    limiting={r.window_id for r in decision.windows if r.decision in (Decision.DRAIN,Decision.WAIT)}
                    if decision.decision in (Decision.DRAIN,Decision.WAIT):
                        hint=max(hint,max((w.reset_at or 0 for w in snapshot.windows if w.window_id in limiting),default=0))
                    reason=failure.value if failure is not None else decision.decision.value
            elif failure is not None: reason=failure.value
            if not fatal and probe.ordinal>=policy.retry.max_attempts:
                reason='retry-budget-exhausted'; fatal=True
            due=None
            if not fatal:
                due=max(now+retry_delay(policy.retry,check.checkpoint_digest,probe.ordinal),hint,probe.started_at+policy.min_poll_interval)
                if due>=task.contract.expires_at:
                    reason='deadline-before-next-check'; fatal=True; due=None
            action=Action.BLOCK if fatal else Action.DEFER
            fields={} if fatal else {'checkpoint_ref':task.checkpoint_ref,'wake_ref':'quota:'+secrets.token_hex(32)}
            event=Event(*key,task.revision,task.attempt,action,now,task.binding.binding_id,task.ownership_epoch,binding=task.binding,**fields)
            new=reduce(task,event)
            payload=canonical({'event':asdict(event),'due_at':due,'quota_check':proof,'recovery_reason':reason})
            new=self.store._commit(task,new,'event',payload,due)
            if not fatal: self._put(key,replace(check,pending=None))
            return IssueResult(new,reason)

    def expire(self,probe,now):
        if type(probe) is not Probe or now<probe.expires_at:
            raise ContractError('probe not expired')
        return self.resolve(probe,now,failure=Failure.TRANSPORT)
