"""M2.6a local statistical task ETA and quota horizon, offline research only."""
from dataclasses import dataclass
from fractions import Fraction

from .lifecycle import ContractError, Support
from .reserve import WindowCost
from .usage import ObservationBuffer, QuotaScope, ref, timestamp


@dataclass(frozen=True, slots=True)
class TimingProfile:
    scope: QuotaScope
    task_kind: str
    config_ref: str

    def __post_init__(self):
        if not isinstance(self.scope, QuotaScope):
            raise ContractError('invalid timing scope')
        ref(self.task_kind)
        ref(self.config_ref)


@dataclass(frozen=True, slots=True)
class DurationSample:
    task_ref: str
    profile: TimingProfile
    active_seconds: int
    completed: bool  # all required criteria satisfied; otherwise right-censored

    def __post_init__(self):
        ref(self.task_ref)
        timestamp(self.active_seconds)
        if not isinstance(self.profile, TimingProfile) or not self.active_seconds or type(self.completed) is not bool:
            raise ContractError('invalid duration sample')


@dataclass(frozen=True, slots=True)
class CompletionEstimate:
    samples: int
    known_completions: int
    possible_completions: int
    lower: Fraction
    upper: Fraction


class TimingHistory:
    """One exact opt-in profile; bounded in-memory samples, no raw task text or inference."""
    def __init__(self, profile, *, max_samples=512, min_samples=20):
        if not isinstance(profile, TimingProfile) or type(max_samples) is not int or type(min_samples) is not int or not 1 <= min_samples <= max_samples <= 4096:
            raise ContractError('invalid timing history policy')
        self.profile = profile
        self.max_samples, self.min_samples = max_samples, min_samples
        self._samples = {}

    def add(self, sample):
        if not isinstance(sample, DurationSample) or sample.profile != self.profile:
            raise ContractError('foreign timing sample')
        prior = self._samples.get(sample.task_ref)
        if prior is not None:
            if prior == sample:
                return False
            if prior.completed or sample.active_seconds < prior.active_seconds:
                raise ContractError('conflicting or regressed duration')
            # An interrupted request can later complete; replace, never double-count.
            del self._samples[sample.task_ref]
        elif len(self._samples) >= self.max_samples:
            del self._samples[next(iter(self._samples))]
        self._samples[sample.task_ref] = sample
        return True

    def estimate(self, profile, elapsed, horizon, *, exclude_task_ref=None):
        """Empirical partial-identification interval, not a confidence bound.

        Exclude known completions at/before elapsed. Include early censored
        records as ambiguous rather than treating them as observed successes.
        No independent-censoring assumption or pooling across profiles.
        """
        if profile != self.profile:
            raise ContractError('foreign timing query')
        timestamp(elapsed)
        timestamp(horizon)
        if exclude_task_ref is not None:
            ref(exclude_task_ref)
        end = elapsed + horizon
        at_risk = [s for s in self._samples.values() if s.task_ref != exclude_task_ref and (not s.completed or s.active_seconds > elapsed)]
        if len(at_risk) < self.min_samples or sum(s.completed for s in at_risk) < 5:
            return None
        known = sum(s.completed and s.active_seconds <= end for s in at_risk)
        ambiguous = sum(not s.completed and s.active_seconds <= end for s in at_risk) if horizon else 0
        n = len(at_risk)
        return CompletionEstimate(n, known, known+ambiguous, Fraction(known,n), Fraction(known+ambiguous,n))


@dataclass(frozen=True, slots=True)
class QuotaHorizon:
    window_id: str
    unit: str
    average_rate: Fraction  # original quota units / second, including shared consumption
    risk_rate: Fraction
    usable_after_age_and_handoff: Fraction
    seconds: Fraction
    intervals: int


def _points(buffer, current):
    if current.reset_at is None:
        return ()
    points = []
    for snap in reversed(buffer.history):
        if snap.support != Support.MOCKED or not snap.coverage_complete or {w.window_id for w in snap.windows} != buffer.expected:
            break
        w = next(w for w in snap.windows if w.window_id == current.window_id)
        if (w.unit, w.capacity, w.reset_at) != (current.unit,current.capacity,current.reset_at) or w.remaining is None or w.error is None or w.exhausted is True:
            break
        if points:
            newer = points[-1]
            if w.measured_at == newer.measured_at:
                continue
            if w.measured_at >= newer.measured_at or w.remaining < newer.remaining:
                break
        points.append(w)
    return tuple(reversed(points))


def quota_horizons(buffer, costs, now):
    """Compute conservative *estimated* horizons; never extrapolate across a reset."""
    if not isinstance(buffer, ObservationBuffer) or buffer.issues(now):
        return None
    if type(costs) is not tuple or any(not isinstance(c, WindowCost) for c in costs):
        raise ContractError('invalid timing costs')
    by_id = {c.window_id:c for c in costs}
    if len(by_id) != len(costs) or set(by_id) != buffer.expected:
        return None
    result = []
    for w in sorted(buffer.latest.windows,key=lambda x:x.window_id):
        c = by_id[w.window_id]
        if c.unit != w.unit or w.exhausted is True or w.remaining == 0:
            return None
        points = _points(buffer,w)
        if len(points) < 4:
            return None
        a,b = points[0],points[-1]
        avg = (a.remaining-b.remaining)/(b.measured_at-a.measured_at)
        rates = sorted((x.remaining-y.remaining+x.error+y.error)/(y.measured_at-x.measured_at)
                       for x,y in zip(points,points[1:]))
        rank = (9*len(rates)+9)//10-1
        risk = max(avg,rates[rank])
        if risk <= 0:
            return None  # zero measured burn is not unlimited quota
        usable = max(Fraction(0),w.remaining-w.error-risk*(now-w.measured_at)-c.handoff-c.boundary)
        seconds = min(usable/risk,Fraction(w.reset_at-now))
        result.append(QuotaHorizon(w.window_id,w.unit,avg,risk,usable,seconds,len(rates)))
    return tuple(result)


@dataclass(frozen=True, slots=True)
class CompletionAdvice:
    allow: bool
    reason: str
    horizon_seconds: int | None = None
    forecast: CompletionEstimate | None = None


def completion_advice(buffer, costs, now, *, history, profile, elapsed,
                      minimum_probability=Fraction(9,10), task_ref=None):
    """Experiment-only override of a fixed DRAIN; never grants actual execution.

    Preserve handoff and next-operation estimate in every window after age
    adjustment. Historical completion is an extra signal, never finish evidence.
    """
    if (not isinstance(buffer, ObservationBuffer) or not isinstance(history, TimingHistory)
            or profile != history.profile or profile.scope != buffer.scope):
        return CompletionAdvice(False,'profile-unavailable')
    if type(minimum_probability) is not Fraction or not 0 < minimum_probability <= 1:
        raise ContractError('invalid completion threshold')
    timestamp(elapsed)
    horizons = quota_horizons(buffer,costs,now)
    if not horizons:
        return CompletionAdvice(False,'quota-horizon-unavailable')
    by_id = {c.window_id:c for c in costs}
    if any(h.usable_after_age_and_handoff <= by_id[h.window_id].next_operation for h in horizons):
        return CompletionAdvice(False,'next-operation-risk')
    seconds = int(min(h.seconds for h in horizons))
    if seconds <= 0:
        return CompletionAdvice(False,'no-usable-horizon',seconds)
    forecast = history.estimate(profile,elapsed,seconds,exclude_task_ref=task_ref)
    if forecast is None:
        return CompletionAdvice(False,'insufficient-history',seconds)
    if forecast.lower < minimum_probability:
        return CompletionAdvice(False,'completion-probability-below-threshold',seconds,forecast)
    return CompletionAdvice(True,'historical-completion-likely',seconds,forecast)
