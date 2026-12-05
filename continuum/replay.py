"""M2.4 deterministic synthetic first-interruption replay; no host or I/O."""
from dataclasses import dataclass
from fractions import Fraction
from random import Random

from .lifecycle import ContractError, Support
from .reserve import Decision, ReserveConfig, WindowCost, evaluate
from .usage import ObservationBuffer, QuotaScope, UsageSnapshot, Window


@dataclass(frozen=True, slots=True)
class Limit:
    name: str
    unit: str
    capacity: int
    initial: int
    period: int  # reset interval in ticks
    handoff: int  # actual cost of draining + checkpoint


@dataclass(frozen=True, slots=True)
class Tick:
    work: tuple[int, ...]
    estimate: tuple[int, ...]
    external: tuple[int, ...]
    lag: int = 0  # receipt at current tick, measurement from lag ticks ago
    missing: bool = False  # last applicable window omitted
    drop: bool = False  # no observation returned
    finish_bound: bool = False  # caller has evidence of total remaining cost


@dataclass(frozen=True, slots=True)
class Trace:
    name: str
    limits: tuple[Limit, ...]
    ticks: tuple[Tick, ...]
    interval: int = 10
    poll_every: int = 1
    max_age: int = 30
    error: int = 0

    def __post_init__(self):
        if (type(self.name) is not str or not self.name.strip() or type(self.limits) is not tuple
                or type(self.ticks) is not tuple or not 1 <= len(self.limits) <= 8 or not 1 <= len(self.ticks) <= 1000
                or any(type(w) is not Limit for w in self.limits) or any(type(t) is not Tick for t in self.ticks)):
            raise ContractError('invalid trace size')
        if len({w.name for w in self.limits}) != len(self.limits):
            raise ContractError('duplicate trace window')
        for w in self.limits:
            if (not w.name or not w.unit or any(type(x) is not int for x in (w.capacity,w.initial,w.period,w.handoff))
                    or not 0 < w.capacity <= 10**9 or not 0 <= w.initial <= w.capacity
                    or not 1 <= w.period <= 10000 or not 0 <= w.handoff <= w.capacity
                    or w.unit == 'percent' and w.capacity != 100):
                raise ContractError('invalid trace limit')
        if any(type(x) is not int or not 1 <= x <= 86400 for x in (self.interval,self.poll_every,self.max_age)) or type(self.error) is not int or not 0 <= self.error <= 10**9:
            raise ContractError('invalid trace timing')
        for i,t in enumerate(self.ticks):
            if any(type(v) is not tuple or len(v) != len(self.limits) or any(type(x) is not int or not 0 <= x <= 10**9 for x in v) for v in (t.work,t.estimate,t.external)):
                raise ContractError('invalid trace consumption')
            if type(t.lag) is not int or not 0 <= t.lag <= 1000 or any(type(x) is not bool for x in (t.missing,t.drop,t.finish_bound)):
                raise ContractError('invalid trace observation')
            if t.finish_bound and (i != len(self.ticks)-1 or any(a > b for a,b in zip(t.work,t.estimate))):
                raise ContractError('finish evidence requires a bounded final operation')


@dataclass(frozen=True, slots=True)
class Outcome:
    trace: str
    policy: str
    status: str  # completed, paused, forced, unknown
    work_done: int
    polls: int
    at: int
    remaining: tuple[int, ...]  # native units, after any handoff
    reason: str
    handoff_cost: tuple[int, ...]


def run(trace: Trace, policy: str, config=ReserveConfig(), *, completion_advisor=None):
    """Replay matched exogenous costs until first stop or completion.

    Only the simulator sees true remaining. Managed policies get delayed or
    missing observations and supplied estimates, never future actual work.
    No continuation, wall-clock or quality claim is modeled here.
    """
    fixed = {'fixed-5': Fraction(1,20), 'fixed-10': Fraction(1,10), 'fixed-15': Fraction(3,20)}
    if policy == 'eta-experiment':
        if not callable(completion_advisor):
            raise ContractError('ETA replay requires an explicit experimental advisor')
        fixed[policy] = fixed['fixed-15']
    elif completion_advisor is not None:
        raise ContractError('unexpected experimental advisor')
    if not isinstance(trace, Trace) or policy not in ('reactive','adaptive',*fixed):
        raise ContractError('invalid replay input')
    limits = trace.limits
    scope = QuotaScope('fake:replay','account','model','trace')
    buffer = ObservationBuffer(scope, tuple(w.name for w in limits), max_age=trace.max_age,
                               min_poll_interval=trace.interval*trace.poll_every)
    remaining = [w.initial for w in limits]
    history = []
    polls = 0
    last_measurement = -1
    zero = (0,)*len(limits)
    for i,t in enumerate(trace.ticks):
        now = i*trace.interval
        for j,w in enumerate(limits):
            if i and i % w.period == 0:
                remaining[j] = w.capacity
            remaining[j] = max(0, remaining[j]-t.external[j])
        history.append(tuple(remaining))
        def outcome(status, reason, handoff=zero):
            return Outcome(trace.name,policy,status,i,polls,now,tuple(remaining),reason,handoff)
        if policy != 'reactive':
            if buffer.claim_poll(now):
                polls += 1
                index = max(0,i-t.lag)
                # Out-of-order delivery is discarded, not mistaken for newer telemetry.
                if not t.drop and index >= last_measurement:
                    windows = tuple(Window(w.name,w.unit,index*trace.interval,history[index][j],w.capacity,
                                           trace.error,(index//w.period+1)*w.period*trace.interval)
                                    for j,w in enumerate(limits))
                    if t.missing: windows = windows[:-1]
                    # Do not overwrite a repeated measurement with a different value.
                    buffer.ingest(UsageSnapshot(scope,now,Support.MOCKED,not t.missing,windows))
                    last_measurement = index
            costs = tuple(WindowCost(w.name,w.unit,w.handoff,0,t.estimate[j],
                                    t.estimate[j] if t.finish_bound else None,
                                    'synthetic-finish-bound' if t.finish_bound else None)
                          for j,w in enumerate(limits))
            if policy == 'adaptive':
                decision = evaluate(buffer,costs,now,config).decision
            elif buffer.issues(now):
                decision = Decision.UNKNOWN
            else:
                windows = buffer.latest.windows
                available = tuple(max(0,w.remaining-w.error) for w in windows)
                reserve = tuple(max(w.handoff,w.capacity*fixed[policy]) for w in limits)
                if any(w.exhausted is True or w.remaining == 0 for w in windows):
                    decision = Decision.WAIT
                elif t.finish_bound and all(a > c.finish + r-w.handoff for a,c,r,w in zip(available,costs,reserve,limits)):
                    decision = Decision.ALLOW
                elif any(a <= r+c.next_operation for a,r,c in zip(available,reserve,costs)):
                    decision = Decision.DRAIN
                else:
                    decision = Decision.ALLOW
            if policy == 'eta-experiment' and decision == Decision.DRAIN:
                # Advisor receives only current observable state; no trace/tick/future costs.
                if completion_advisor(buffer,costs,now) is True:
                    decision = Decision.ALLOW
            if decision == Decision.UNKNOWN:
                return outcome('unknown','telemetry-or-estimate-unavailable')
            if decision == Decision.WAIT:
                return outcome('forced','observed-exhaustion-without-checkpoint')
            if decision == Decision.DRAIN:
                charge = tuple(w.handoff for w in limits)
                if any(a < c for a,c in zip(remaining,charge)):
                    return outcome('forced','insufficient-handoff-budget')
                remaining[:] = [a-c for a,c in zip(remaining,charge)]
                return outcome('paused','safe-handoff',charge)
        if any(a < c for a,c in zip(remaining,t.work)):
            return outcome('forced','operation-exceeds-true-quota')
        remaining[:] = [a-c for a,c in zip(remaining,t.work)]
    return Outcome(trace.name,policy,'completed',len(trace.ticks),polls,len(trace.ticks)*trace.interval,tuple(remaining),'all-work-completed',zero)


def fixtures():
    short = Limit('short','percent',100,100,100,3)
    long = Limit('long','requests',1000,1000,200,20)
    def ticks(costs, **kw):
        return tuple(Tick((c,10*c),(c,10*c),(0,0),**kw) for c in costs)
    yield Trace('steady', (short,long), ticks([4]*30))
    yield Trace('short-finish', (short,long), ticks([5]*8))
    yield Trace('sudden-burst', (short,long), ticks([4]*6+[70,12]))
    yield Trace('slow-then-burst', (short,long), ticks([2]*12+[30]*4))
    yield Trace('delayed', (short,long), ticks([6]*24,lag=2))
    yield Trace('shared-account', (short,long), tuple(Tick((4,40),(4,40),(20 if i%5==4 else 0,0)) for i in range(30)))
    yield Trace('overlapping-resets', (Limit('short','percent',100,70,6,3),Limit('long','requests',1000,650,15,20)), ticks([10]*20))
    yield Trace('missing-window', (short,long), ticks([4]*3)+ticks([4],missing=True)+ticks([4]*8))
    yield Trace('dropped-updates', (short,long), ticks([2]*3)+ticks([2]*6,drop=True)+ticks([2]*8))
    yield Trace('bounded-finish', (Limit('short','percent',100,12,100,3),long), ticks([3],finish_bound=True))
    yield Trace('underestimated-operation', (short,long), (Tick((98,50),(2,20),(0,0)),Tick((4,40),(2,20),(0,0))))
    yield Trace('long-window-limiting', (short,Limit('long','requests',1000,160,200,20)), ticks([4]*20))


def generated(seed=20261205, count=120):
    """Seeded stress workload; not a random sample of real provider usage."""
    rng = Random(seed)
    for i in range(count):
        limits=(Limit('short','percent',100,rng.randint(30,100),rng.randint(8,35),3),
                Limit('long','requests',1000,rng.randint(250,1000),rng.randint(15,60),20))
        steps=[]
        for j in range(rng.randint(5,35)):
            c=rng.randint(1,8)+(rng.randint(10,35) if rng.randrange(10)==0 else 0)
            steps.append(Tick((c,c*8),(max(1,c+rng.randint(-4,3)),max(1,c*8+rng.randint(-25,20))),
                              (rng.randint(5,25) if rng.randrange(8)==0 else 0,rng.randint(30,120) if rng.randrange(8)==0 else 0),
                              lag=i%3,missing=rng.randrange(60)==0,drop=rng.randrange(20)==0))
        yield Trace(f'generated-{i:03}',limits,tuple(steps),poll_every=1+i%2,error=i%2)


POLICIES=('reactive','fixed-5','fixed-10','fixed-15','adaptive')


def compare(traces):
    rows=[]
    for trace in traces:
        outcomes=[run(trace,p) for p in POLICIES]
        # Hindsight definition: a successful pause is unnecessary in this
        # first-stop model if the matched reactive path finishes all work.
        complete=outcomes[0].status=='completed'
        rows.extend((o, o.status=='paused' and complete) for o in outcomes)
    return tuple(rows)


def report(traces):
    traces=tuple(traces)
    rows=compare(traces)
    return {p: {**{s:sum(o.status==s for o,_ in rows if o.policy==p) for s in ('completed','paused','forced','unknown')},
                'unnecessary_pauses':sum(flag for o,flag in rows if o.policy==p),
                'work_done':sum(o.work_done for o,_ in rows if o.policy==p),
                'polls':sum(o.polls for o,_ in rows if o.policy==p)} for p in POLICIES}


def pause_totals(traces):
    """Separate quota units and windows; never aggregate percentage and requests."""
    traces=tuple(traces)
    if len({t.name for t in traces}) != len(traces):
        raise ContractError('duplicate trace name')
    inventory={t.name:t.limits for t in traces}
    totals={p:{} for p in POLICIES}
    for o,_ in compare(traces):
        if o.status != 'paused':
            continue
        for i,w in enumerate(inventory[o.trace]):
            key=f'{w.name}:{w.unit}'
            row=totals[o.policy].setdefault(key,{'count':0,'remaining_sum':0,'handoff_sum':0})
            row['count']+=1
            row['remaining_sum']+=o.remaining[i]
            row['handoff_sum']+=o.handoff_cost[i]
    return totals


if __name__ == '__main__':
    import json
    cases=tuple(fixtures())
    stress=tuple(generated())
    print(json.dumps({'fixtures':report(cases), 'generated':report(stress),
                      'fixture_pause_totals':pause_totals(cases), 'generated_pause_totals':pause_totals(stress)},indent=2))
