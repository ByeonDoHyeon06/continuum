"""M2.7a provisional fixed reserve, offline decisions only."""
from dataclasses import dataclass
from fractions import Fraction

from .lifecycle import ContractError
from .reserve import Decision, ReserveDecision, WindowCost, WindowDecision
from .usage import ObservationBuffer


@dataclass(frozen=True, slots=True)
class BaselineConfig:
    fraction: Fraction = Fraction(3, 20)

    def __post_init__(self):
        if type(self.fraction) is not Fraction or not 0 < self.fraction <= 1:
            raise ContractError('invalid baseline reserve fraction')


def evaluate_baseline(buffer, costs, now, config=BaselineConfig()):
    """Fixed native-window policy; an ALLOW is never launch authority.

    This is a new offline candidate, not a replacement for reserve.evaluate.
    No statistical model is consulted, and no future reset credit is assumed.
    """
    if not isinstance(buffer, ObservationBuffer) or not isinstance(config, BaselineConfig):
        raise ContractError('invalid baseline input')
    issues = buffer.issues(now, simulation=True)
    if issues:
        return ReserveDecision(Decision.UNKNOWN, issues)
    if type(costs) is not tuple or any(not isinstance(c, WindowCost) for c in costs):
        raise ContractError('invalid baseline costs')
    by_id = {c.window_id: c for c in costs}
    if len(by_id) != len(costs) or set(by_id) != buffer.expected:
        return ReserveDecision(Decision.UNKNOWN, ('incomplete-cost-coverage',))
    if any(by_id[w.window_id].unit != w.unit for w in buffer.latest.windows):
        return ReserveDecision(Decision.UNKNOWN, ('cost-unit-mismatch',))
    rows = []
    for w in sorted(buffer.latest.windows, key=lambda w: w.window_id):
        c = by_id[w.window_id]
        available = max(Fraction(0), w.remaining-w.error)
        if w.exhausted is True or w.remaining == 0:
            reserve, margin, method, fits, d = None, Fraction(0), 'exhausted', False, Decision.WAIT
        elif w.capacity is None:
            reserve, margin, method, fits, d = None, Fraction(0), 'capacity-unknown', False, Decision.UNKNOWN
        else:
            base = c.handoff+c.boundary
            reserve = max(base, w.capacity*config.fraction)
            margin = reserve-base
            method = 'fixed-reserve'
            # A finish estimate is not sufficient to bypass this provisional floor.
            fits = False
            d = Decision.DRAIN if available <= reserve+c.next_operation else Decision.ALLOW
        rows.append(WindowDecision(w.window_id,w.unit,available,reserve,c.next_operation,
                                   margin,0,method,fits,d))
    states = {r.decision for r in rows}
    for decision, reason in ((Decision.WAIT,'reported-exhaustion'),
                             (Decision.UNKNOWN,'unknown-capacity'),
                             (Decision.DRAIN,'fixed-reserve-triggered'),
                             (Decision.ALLOW,'all-windows-above-fixed-reserve')):
        if decision in states:
            return ReserveDecision(decision,(reason,),tuple(rows))
    raise ContractError('empty baseline inventory')
