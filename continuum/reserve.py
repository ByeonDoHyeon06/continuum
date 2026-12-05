"""Deterministic per-window reserve policy (M2.2, offline candidate only)."""
from dataclasses import dataclass
from enum import Enum
from fractions import Fraction

from .lifecycle import ContractError, Support
from .usage import ObservationBuffer, quantity, ref, timestamp


class Decision(str, Enum):
    ALLOW = 'allow'
    DRAIN = 'drain'
    WAIT = 'wait'
    UNKNOWN = 'unknown'


@dataclass(frozen=True, slots=True)
class WindowCost:
    window_id: str
    unit: str
    handoff: Fraction | int
    boundary: Fraction | int
    next_operation: Fraction | int
    finish: Fraction | int | None = None
    finish_evidence: str | None = None

    def __post_init__(self):
        ref(self.window_id)
        ref(self.unit)
        for field in ('handoff', 'boundary', 'next_operation', 'finish'):
            value = getattr(self, field)
            if field != 'finish' or value is not None:
                object.__setattr__(self, field, quantity(value))
        if (self.finish is None) != (self.finish_evidence is None):
            raise ContractError('finish estimate needs evidence')
        if self.finish_evidence is not None:
            ref(self.finish_evidence)


@dataclass(frozen=True, slots=True)
class ReserveConfig:
    cold_fraction: Fraction = Fraction(1, 10)
    quantile: Fraction = Fraction(9, 10)
    min_intervals: int = 3
    forecast_seconds: int = 30

    def __post_init__(self):
        for v in (self.cold_fraction, self.quantile):
            if type(v) is not Fraction or not 0 < v <= 1:
                raise ContractError('invalid policy fraction')
        for n in (self.min_intervals, self.forecast_seconds):
            timestamp(n)
        if not 1 <= self.min_intervals <= 255 or not 1 <= self.forecast_seconds <= 3600:
            raise ContractError('invalid policy horizon')


@dataclass(frozen=True, slots=True)
class WindowDecision:
    window_id: str
    unit: str
    available: Fraction
    reserve: Fraction | None
    next_operation: Fraction
    margin: Fraction
    samples: int
    method: str
    finish_fits: bool
    decision: Decision


@dataclass(frozen=True, slots=True)
class ReserveDecision:
    decision: Decision
    reasons: tuple[str, ...]
    windows: tuple[WindowDecision, ...] = ()


def _rates(buffer, current, now):
    """Only contiguous, matching-unit, same-reset observations train the rate."""
    if current.reset_at is None:
        return ()
    points = []
    for snapshot in reversed(buffer.history):
        if snapshot.support != Support.MOCKED or not snapshot.coverage_complete or {w.window_id for w in snapshot.windows} != buffer.expected:
            break
        w = next((w for w in snapshot.windows if w.window_id == current.window_id), None)
        if w is None or w.unit != current.unit or w.capacity != current.capacity or w.reset_at != current.reset_at or w.remaining is None or w.error is None or w.measured_at > now:
            break
        if points and w.measured_at == points[-1].measured_at:
            continue
        if points and (w.measured_at >= points[-1].measured_at or w.remaining < points[-1].remaining):
            # An increase in remaining may be a reset/correction; never train across it.
            break
        points.append(w)
    points.reverse()
    return tuple((a.remaining - b.remaining + a.error + b.error) / (b.measured_at - a.measured_at)
                 for a, b in zip(points, points[1:]))


def evaluate(buffer: ObservationBuffer, costs: tuple[WindowCost, ...], now: int,
             config: ReserveConfig = ReserveConfig()):
    """Pure policy: a decision is not permission to pause, launch or schedule."""
    if not isinstance(buffer, ObservationBuffer) or not isinstance(config, ReserveConfig):
        raise ContractError('invalid reserve inputs')
    issues = buffer.issues(now, simulation=True)
    if issues:
        return ReserveDecision(Decision.UNKNOWN, issues)
    if type(costs) is not tuple or any(not isinstance(c, WindowCost) for c in costs):
        raise ContractError('invalid operation cost collection')
    cost_map = {c.window_id: c for c in costs}
    if len(cost_map) != len(costs) or set(cost_map) != buffer.expected:
        return ReserveDecision(Decision.UNKNOWN, ('incomplete-cost-coverage',))
    results = []
    for w in sorted(buffer.latest.windows, key=lambda w: w.window_id):
        c = cost_map[w.window_id]
        if c.unit != w.unit:
            return ReserveDecision(Decision.UNKNOWN, ('cost-unit-mismatch',))
        available = max(Fraction(0), w.remaining - w.error)
        if w.exhausted is True or w.remaining == 0:
            results.append(WindowDecision(w.window_id, w.unit, available, None, c.next_operation,
                                          Fraction(0), 0, 'exhausted', False, Decision.WAIT))
            continue
        rates = sorted(_rates(buffer, w, now))
        base = c.handoff + c.boundary
        if len(rates) >= config.min_intervals:
            rank = config.quantile * len(rates)
            index = (rank.numerator + rank.denominator - 1) // rank.denominator - 1
            margin = rates[index] * (now - w.measured_at + config.forecast_seconds)
            reserve = base + margin
            method = 'empirical-quantile'
        elif w.capacity is not None:
            floor = w.capacity * config.cold_fraction
            reserve = max(base, floor)
            margin = reserve - base
            method = 'cold-start-floor'
        else:
            results.append(WindowDecision(w.window_id, w.unit, available, None, c.next_operation,
                                          Fraction(0), len(rates), 'insufficient-history', False, Decision.UNKNOWN))
            continue
        fits = c.finish is not None and available > c.finish + margin
        decision = Decision.DRAIN if available <= reserve + c.next_operation else Decision.ALLOW
        results.append(WindowDecision(w.window_id, w.unit, available, reserve, c.next_operation,
                                      margin, len(rates), method, fits, decision))
    states = {w.decision for w in results}
    if Decision.WAIT in states:
        decision, reason = Decision.WAIT, 'reported-exhaustion'
    elif Decision.UNKNOWN in states:
        decision, reason = Decision.UNKNOWN, 'insufficient-window-estimate'
    elif all(w.finish_fits for w in results):
        decision, reason = Decision.ALLOW, 'bounded-finish-fits-all-windows'
    elif Decision.DRAIN in states:
        decision, reason = Decision.DRAIN, 'reserve-triggered'
    else:
        decision, reason = Decision.ALLOW, 'all-windows-above-reserve'
    return ReserveDecision(decision, (reason,), tuple(results))
