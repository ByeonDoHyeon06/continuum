"""M2.6c bounded synthetic continuation, not a host or a scheduler."""
from dataclasses import dataclass, asdict
from fractions import Fraction
from random import Random
from time import process_time_ns

from .context_eta import advise
from .context_experiment import archives, cases, SCOPE
from .eligibility import EligibilityPlanner, Failure, Phase
from .lifecycle import ContractError, Support
from .replay import Trace
from .reserve import Decision, WindowCost, evaluate
from .usage import ObservationBuffer, UsageSnapshot, Window

POLICIES = ('native-zero-loss', 'reactive', 'fixed-5', 'fixed-10', 'fixed-15', 'adaptive', 'context-eta')
SEEDS = (20261213, 20261214)


@dataclass(frozen=True, slots=True)
class WallTick:
    external: tuple[int, ...]
    drop: bool = False
    missing: bool = False


@dataclass(frozen=True, slots=True)
class Result:
    status: str
    seconds: int
    progress: int
    pauses: int
    forced: int
    unknown: int
    recoveries: int
    rework: int
    polls: int
    work_spent: tuple[int, ...]
    overhead_spent: tuple[int, ...]
    overrides: int
    wait_seconds: int
    recovery_seconds: int
    checkpoint_seconds: int
    operation_seconds: int


def wall_trace(trace, seed, length):
    """Exogenous load is indexed by wall time, not by the policy's progress."""
    rng = Random(seed)
    return tuple(WallTick(tuple(rng.randint(1,max(1,w.capacity//10)) if rng.randrange(12)==0 else 0
                                for w in trace.limits),rng.randrange(40)==0,rng.randrange(100)==0)
                 for _ in range(length))


def run(trace, signals, wall, policy, *, history=None, redo=2, max_cycles=24, manual_delay=0):
    if (not isinstance(trace, Trace) or policy not in POLICIES or len(signals)!=len(trace.ticks)
            or not wall or len(wall)>10000 or type(redo) is not int or not 0<=redo<=20
            or type(max_cycles) is not int or not 1<=max_cycles<=100
            or type(manual_delay) is not int or not 0<=manual_delay<=100
            or (manual_delay and policy!='reactive')):
        raise ContractError('invalid multi-cycle experiment')
    n=len(trace.limits); dt=trace.interval
    if any(type(x) is not WallTick or len(x.external)!=n or any(type(v) is not int or v<0 for v in x.external)
           or type(x.drop) is not bool or type(x.missing) is not bool for x in wall):
        raise ContractError('invalid wall trace')
    if policy=='context-eta' and history is None:
        raise ContractError('explicit history required')
    limits=trace.limits
    b=ObservationBuffer(SCOPE,tuple(w.name for w in limits),max_age=trace.max_age,min_poll_interval=dt*trace.poll_every)
    remaining=[w.initial for w in limits]; snapshots=[]; last=-1
    spent=[0]*n; overhead=[0]*n
    cursor=saved=pauses=forced=unknown=recoveries=rework=polls=overrides=0
    wait_ticks=recovery_ticks=checkpoint_ticks=operation_ticks=0
    planner=None; recovering=False; manual_until=None
    handoff=tuple(w.handoff for w in limits)
    recovery=tuple(max(1,w.handoff//2) if w.handoff else 0 for w in limits)
    # This is a scenario assumption: a failed action burns available quota,
    # then at most redo previously successful operations are lost.
    def charge(cost,dest):
        ok=all(a>=c for a,c in zip(remaining,cost))
        for j,c in enumerate(cost):
            x=min(c,remaining[j]); remaining[j]-=x; dest[j]+=x
        return ok
    def rollback():
        nonlocal cursor,rework
        loss=min(cursor-saved,0 if policy=='native-zero-loss' else redo)
        cursor-=loss; rework+=loss
    def result(status,seconds):
        return Result(status,seconds,cursor,pauses,forced,unknown,recoveries,rework,polls,tuple(spent),tuple(overhead),overrides,wait_ticks*dt,recovery_ticks*dt,checkpoint_ticks*dt,operation_ticks*dt)
    def costs(resume=False):
        tick=trace.ticks[cursor]
        return tuple(WindowCost(w.name,w.unit,w.handoff,0,tick.estimate[j]+(recovery[j] if resume else 0)) for j,w in enumerate(limits))
    def observe(i,index,missing):
        nonlocal last
        if index<last: return
        windows=tuple(Window(w.name,w.unit,index*dt,snapshots[index][j],w.capacity,trace.error,
                             (index//w.period+1)*w.period*dt) for j,w in enumerate(limits))
        b.ingest(UsageSnapshot(SCOPE,i*dt,Support.MOCKED,not missing,windows[:-1] if missing else windows))
        last=index
    def new_planner(now):
        return EligibilityPlanner(b,costs(True),now=now,deadline=len(wall)*dt,seed=trace.name) if now<len(wall)*dt else None
    def begin(now):
        nonlocal manual_until
        if manual_delay:
            manual_until=now+manual_delay*dt
            return None
        return new_planner(now)
    for i,event in enumerate(wall):
        now=i*dt
        for j,w in enumerate(limits):
            if i and i%w.period==0: remaining[j]=w.capacity
            remaining[j]=max(0,remaining[j]-event.external[j])
        snapshots.append(tuple(remaining))
        if manual_until is not None:
            if now<manual_until:
                wait_ticks+=1
                continue
            manual_until=None
            planner=new_planner(now)
        if planner is not None:
            if planner.state.phase==Phase.BLOCKED: return result('blocked',now)
            wait_ticks+=1
            ticket=planner.claim(now)
            if ticket is None:
                if planner.state.phase==Phase.BLOCKED: return result('blocked',now+dt)
                continue
            polls+=1
            if event.drop:
                state=planner.resolve(ticket,now,failure=Failure.TRANSPORT)
            else:
                # Dedicated recheck returns fresh measurements, not cached polling data.
                observe(i,i,event.missing)
                state=planner.resolve(ticket,now)
            if state.phase==Phase.BLOCKED: return result('blocked',now+dt)
            if state.phase==Phase.READY:
                planner=None; recovering=True
            continue  # the probe consumes one tick; launch cannot occur on this tick
        if recovering:
            recovery_ticks+=1
            recovering=False
            if charge(recovery,overhead): recoveries+=1
            else:
                forced+=1; rollback(); planner=begin(now+dt)
                if pauses+forced>=max_cycles: return result('cycle-limit',now+dt)
            continue
        tick=trace.ticks[cursor]; c=costs()
        d=Decision.ALLOW
        if policy not in ('native-zero-loss','reactive'):
            if b.claim_poll(now):
                polls+=1
                if not event.drop:
                    observe(i,max(0,i-tick.lag),event.missing)
            if policy=='adaptive': d=evaluate(b,c,now).decision
            elif b.issues(now): d=Decision.UNKNOWN
            else:
                by={w.window_id:w for w in b.latest.windows}
                fraction=Fraction(int(policy.split('-')[1]),100) if policy.startswith('fixed-') else Fraction(15,100)
                if any(by[w.name].remaining==0 or by[w.name].exhausted is True for w in limits): d=Decision.WAIT
                elif any(max(0,by[w.name].remaining-by[w.name].error)<=max(w.handoff,w.capacity*fraction)+c[j].next_operation for j,w in enumerate(limits)): d=Decision.DRAIN
            if policy=='context-eta' and d==Decision.DRAIN:
                phase,age=signals[cursor]
                if advise(b,c,now,history=history,phase=phase,phase_elapsed=age,task_ref=trace.name).allow:
                    d=Decision.ALLOW; overrides+=1
        if d in (Decision.DRAIN,Decision.UNKNOWN,Decision.WAIT):
            checkpoint_ticks+=1
            if d==Decision.UNKNOWN: unknown+=1
            if d==Decision.WAIT or (cursor>saved and not charge(handoff,overhead)):
                forced+=1; rollback()
            else:
                saved=cursor; pauses+=1
            planner=begin(now+dt)
        else:
            operation_ticks+=1
            if charge(tick.work,spent):
                cursor+=1
                if cursor==len(trace.ticks): return result('completed',now+dt)
            else:
                forced+=1; rollback(); planner=begin(now+dt)
        if pauses+forced>=max_cycles: return result('cycle-limit',now+dt)
    return result('deadline',len(wall)*dt)


def summarize(results):
    rows=tuple(results); complete=[r for r in rows if r.status=='completed']
    return {'cases':len(rows),'completed':len(complete),'blocked':sum(r.status=='blocked' for r in rows),
            'deadline':sum(r.status=='deadline' for r in rows),'cycle_limit':sum(r.status=='cycle-limit' for r in rows),
            'elapsed_sum':sum(r.seconds for r in rows),'completed_seconds_sum':sum(r.seconds for r in complete),
            **{k:sum(getattr(r,k) for r in rows) for k in ('pauses','forced','unknown','recoveries','rework','polls','overrides','wait_seconds','recovery_seconds','checkpoint_seconds','operation_seconds')},
            'work_spent':[sum(r.work_spent[j] for r in rows) for j in range(len(rows[0].work_spent))],
            'overhead_spent':[sum(r.overhead_spent[j] for r in rows) for j in range(len(rows[0].overhead_spent))]}


def compare(seed, histories, *, shifted=False, count=120, ticks=400):
    results={p:[] for p in POLICIES}; pairs=[]
    for i,(kind,t,signals) in enumerate(cases(seed,count,shift=shifted)):
        wall=wall_trace(t,seed*1000+i,ticks)
        row={p:run(t,signals,wall,p,history=histories[kind]) for p in POLICIES}
        for p,r in row.items(): results[p].append(r)
        pairs.append({'task':t.name,'results':{p:asdict(r) for p,r in row.items()}})
    report={p:summarize(r) for p,r in results.items()}
    both=[(a,b) for a,b in zip(results['fixed-15'],results['context-eta']) if a.status==b.status=='completed']
    comparison={'both_completed':len(both),'fixed_seconds':sum(a.seconds for a,b in both),'eta_seconds':sum(b.seconds for a,b in both),
                'eta_faster':sum(b.seconds<a.seconds for a,b in both),'eta_slower':sum(b.seconds>a.seconds for a,b in both)}
    # Predeclared engineering screen, not a statistical test: no completion or forced-stop regression,
    # at least 5% faster on jointly completed cases, no increase in total rework.
    a,b=report['fixed-15'],report['context-eta']
    gate=(b['completed']>=a['completed'] and b['forced']<=a['forced'] and b['rework']<=a['rework'] and
          bool(both) and 100*comparison['eta_seconds']<=95*comparison['fixed_seconds'])
    return {'metrics':report,'paired':comparison,'gate':gate,'rows':pairs}


def experiment():
    h=archives()
    return {'schema_version':1,'seeds':SEEDS,'cases_per_suite':120,'wall_ticks':400,'redo':2,'max_cycles':24,
            'matched':compare(SEEDS[0],h),'shifted':compare(SEEDS[1],h,shifted=True)}


def profile(iterations=100):
    """Local advisor CPU only, same synthetic fresh observation, warmed archive."""
    h=archives()['quick']; t=next(cases(SEEDS[0],1))[1]
    b=ObservationBuffer(SCOPE,('short','long'))
    b.ingest(UsageSnapshot(SCOPE,30,Support.MOCKED,True,(Window('short','percent',30,18,100,0,300),Window('long','requests',30,200,1000,0,300))))
    c=tuple(WindowCost(w.name,w.unit,w.handoff,0,2 if w.unit=='percent' else 16) for w in t.limits)
    args=dict(history=h,phase='verify',phase_elapsed=0,task_ref='profile')
    answer=advise(b,c,30,**args)
    start=process_time_ns()
    for _ in range(iterations): advise(b,c,30,**args)
    return {'iterations':iterations,'cpu_ns':process_time_ns()-start,'reason':answer.reason,'cohort':answer.samples,'fits':answer.fits}


if __name__=='__main__':
    import argparse, json
    p=argparse.ArgumentParser(); p.add_argument('--profile',action='store_true'); p.add_argument('--rows',action='store_true'); a=p.parse_args()
    out=profile() if a.profile else experiment()
    if not a.profile and not a.rows:
        for suite in ('matched','shifted'): del out[suite]['rows']
    print(json.dumps(out,indent=2))
