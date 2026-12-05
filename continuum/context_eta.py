"""M2.6b offline phase-conditioned, joint native-quota completion advisor."""
from dataclasses import dataclass
from fractions import Fraction

from .eta import TimingProfile, _points
from .lifecycle import ContractError
from .reserve import WindowCost
from .usage import ObservationBuffer, ref, timestamp


@dataclass(frozen=True, slots=True)
class PhaseRecord:
    task_ref: str
    phase: str
    phase_steps: int
    exited: bool
    completed: bool
    # Gross observed consumption and contemporaneous estimate, from phase entry.
    steps: tuple[tuple[tuple[int, ...], tuple[int, ...]], ...]


@dataclass(frozen=True, slots=True)
class Advice:
    allow: bool
    reason: str
    samples: int = 0
    fits: int = 0


class PhaseHistory:
    """One exact profile and ordered native unit inventory; no task text or I/O."""
    def __init__(self, profile, inventory, interval, *, max_records=2048):
        if not isinstance(profile, TimingProfile) or type(inventory) is not tuple or not 1 <= len(inventory) <= 64:
            raise ContractError('invalid phase profile')
        for key, unit in inventory:
            ref(key); ref(unit)
        if len({x[0] for x in inventory}) != len(inventory):
            raise ContractError('duplicate window')
        timestamp(interval)
        if not 1 <= interval <= 3600 or type(max_records) is not int or not 1 <= max_records <= 4096:
            raise ContractError('invalid history bounds')
        self.profile, self.inventory, self.interval = profile, inventory, interval
        self.max_records = max_records
        self._records = {}

    def add(self, r):
        if not isinstance(r, PhaseRecord):
            raise ContractError('invalid phase record')
        ref(r.task_ref); ref(r.phase)
        if (type(r.steps) is not tuple or not 1 <= len(r.steps) <= 1000 or type(r.phase_steps) is not int
                or not 1 <= r.phase_steps <= len(r.steps) or type(r.exited) is not bool or type(r.completed) is not bool
                or r.completed and not r.exited or not r.exited and r.phase_steps != len(r.steps)):
            raise ContractError('invalid phase observation')
        for step in r.steps:
            if type(step) is not tuple or len(step) != 2 or any(type(v) is not tuple or len(v) != len(self.inventory) or any(type(x) is not int or not 0 <= x <= 10**9 for x in v) for v in step):
                raise ContractError('invalid phase cost')
        key = (r.task_ref,r.phase)
        old = self._records.get(key)
        if old == r:
            return False
        if old is not None:
            raise ContractError('conflicting archive record')
        if len(self._records) >= self.max_records:
            del self._records[next(iter(self._records))]
        self._records[key] = r
        return True

    def cohort(self, phase, age, exclude):
        return tuple(r for r in self._records.values() if r.phase == phase and r.task_ref != exclude
                     and not (r.exited and age >= r.phase_steps))


def advise(buffer, costs, now, *, history, phase, phase_elapsed, task_ref):
    """Research-only reconsideration of DRAIN, not execution authority.

    Age margin uses historical gross rates only for elapsed telemetry lag.
    Future risk uses joint historical remaining demand, not a second rate margin.
    """
    timestamp(now); timestamp(phase_elapsed); ref(phase); ref(task_ref)
    if not isinstance(history, PhaseHistory) or not isinstance(buffer, ObservationBuffer) or buffer.scope != history.profile.scope or buffer.issues(now):
        return Advice(False,'observation-unavailable')
    if phase_elapsed > now or phase_elapsed % history.interval:
        return Advice(False,'phase-age-unavailable')
    if type(costs) is not tuple or any(not isinstance(c,WindowCost) for c in costs):
        raise ContractError('invalid phase costs')
    by_cost = {c.window_id:c for c in costs}
    by_window = {w.window_id:w for w in buffer.latest.windows}
    if len(by_cost) != len(costs) or set(by_cost) != buffer.expected or set(k for k,_ in history.inventory) != buffer.expected:
        return Advice(False,'inventory-mismatch')
    budgets, resets = [], []
    for key,unit in history.inventory:
        w,c = by_window[key],by_cost[key]
        if w.unit != unit or c.unit != unit or w.reset_at is None or w.remaining == 0 or w.exhausted is True:
            return Advice(False,'window-unavailable')
        age = now-w.measured_at
        margin = Fraction(0)
        if age:
            points = _points(buffer,w)
            if len(points) < 4:
                return Advice(False,'lag-risk-unavailable')
            margin = age * max((a.remaining-b.remaining+a.error+b.error)/(b.measured_at-a.measured_at) for a,b in zip(points,points[1:]))
        budgets.append(max(Fraction(0),w.remaining-w.error-margin-c.handoff-c.boundary))
        resets.append(w.reset_at-now)
    index = phase_elapsed//history.interval
    cohort = history.cohort(phase,index,task_ref)
    observed = tuple(r for r in cohort if index < len(r.steps))
    if len(cohort) < 30 or len(observed) < 30 or sum(r.completed for r in observed) < 10:
        return Advice(False,'insufficient-phase-history',len(cohort))
    # Empirical 90th percentile positive next-operation error, gross native units.
    for j,(key,_) in enumerate(history.inventory):
        errors = sorted(max(0,r.steps[index][0][j]-r.steps[index][1][j]) for r in observed)
        upper = errors[(9*len(errors)+9)//10-1]
        if budgets[j] <= by_cost[key].next_operation+upper:
            return Advice(False,'next-operation-risk',len(cohort))
    fits = 0
    for r in observed:
        if not r.completed:
            continue  # censoring is not a completed or safe task
        suffix = r.steps[index:]
        if len(suffix)*history.interval >= min(resets):
            continue  # never count future reset credit
        if all(sum(step[0][j] for step in suffix) < budgets[j] for j in range(len(budgets))):
            fits += 1
    # A descriptive conservative cohort fraction, not a confidence guarantee.
    allow = 5*fits >= 4*len(cohort)
    return Advice(allow,'joint-completion-likely' if allow else 'joint-completion-below-threshold',len(cohort),fits)
