"""M2 offline quota contracts and bounded observation; no provider I/O."""
from dataclasses import dataclass
from fractions import Fraction
from collections import deque

from .lifecycle import ContractError, Support

MAX_TIME = (1 << 63) - 1
MAX_WINDOWS = 64


def timestamp(value):
    if type(value) is not int or not 0 <= value <= MAX_TIME:
        raise ContractError('invalid observation time')


def ref(value):
    if type(value) is not str or not value.strip() or len(value) > 256:
        raise ContractError('invalid quota reference')


def quantity(value):
    # Adapters must explicitly normalize decimals to exact fractions, never float.
    if type(value) not in (int, Fraction) or value < 0 or value > 10**18:
        raise ContractError('invalid quota quantity')
    value = Fraction(value)
    if value.denominator > 10**9:
        raise ContractError('quota precision too large')
    return value


@dataclass(frozen=True, slots=True)
class QuotaScope:
    provider: str
    account_ref: str
    model_ref: str
    source: str

    def __post_init__(self):
        for value in (self.provider, self.account_ref, self.model_ref, self.source):
            ref(value)


@dataclass(frozen=True, slots=True)
class Window:
    window_id: str
    unit: str
    measured_at: int
    remaining: Fraction | int | None
    capacity: Fraction | int | None
    error: Fraction | int | None
    reset_at: int | None = None
    exhausted: bool | None = None

    def __post_init__(self):
        ref(self.window_id)
        ref(self.unit)
        if self.unit in ('context_tokens', 'context_percent'):
            raise ContractError('context window is not quota')
        timestamp(self.measured_at)
        if self.reset_at is not None:
            timestamp(self.reset_at)
            if self.reset_at <= self.measured_at:
                raise ContractError('reset does not follow measurement')
        for field in ('remaining', 'capacity', 'error'):
            value = getattr(self, field)
            if value is not None:
                object.__setattr__(self, field, quantity(value))
        if self.capacity is not None and (not self.capacity or self.remaining is not None and self.remaining > self.capacity):
            raise ContractError('inconsistent quota capacity')
        if self.unit == 'percent' and (self.capacity != 100 or self.remaining is not None and self.remaining > 100):
            raise ContractError('percent uses 0–100 percentage points')
        if type(self.exhausted) not in (bool, type(None)):
            raise ContractError('invalid exhaustion status')
        if self.exhausted is False and self.remaining == 0:
            raise ContractError('contradictory exhaustion status')


@dataclass(frozen=True, slots=True)
class UsageSnapshot:
    scope: QuotaScope
    received_at: int
    support: Support
    coverage_complete: bool
    windows: tuple[Window, ...]

    def __post_init__(self):
        timestamp(self.received_at)
        if not isinstance(self.scope, QuotaScope) or not isinstance(self.support, Support) or type(self.coverage_complete) is not bool:
            raise ContractError('invalid usage snapshot')
        if type(self.windows) is not tuple or len(self.windows) > MAX_WINDOWS or any(not isinstance(w, Window) for w in self.windows):
            raise ContractError('invalid window collection')
        if len({w.window_id for w in self.windows}) != len(self.windows):
            raise ContractError('duplicate quota window')
        if any(w.measured_at > self.received_at for w in self.windows):
            raise ContractError('measurement from future')


class ObservationBuffer:
    """One trusted logical source/scope and fixed expected window inventory.

    Timestamp arguments are injected UTC seconds, not a trusted clock. The
    caller schedules polling; this object only permits bounded attempts.
    """
    def __init__(self, scope, expected_windows, *, max_age=60, min_poll_interval=10, history_size=64):
        if not isinstance(scope, QuotaScope) or type(expected_windows) is not tuple or not 1 <= len(expected_windows) <= MAX_WINDOWS:
            raise ContractError('invalid observation inventory')
        for key in expected_windows:
            ref(key)
        if len(set(expected_windows)) != len(expected_windows):
            raise ContractError('duplicate expected window')
        for n in (max_age, min_poll_interval, history_size):
            timestamp(n)
            if not n:
                raise ContractError('invalid observation policy')
        if history_size > 256:
            raise ContractError('history bound exceeded')
        self.scope = scope
        self.expected = frozenset(expected_windows)
        self.max_age = max_age
        self.min_poll_interval = min_poll_interval
        self._samples = deque(maxlen=history_size)
        self._last_poll = None
        self._watermarks = {}

    @property
    def latest(self):
        return self._samples[-1] if self._samples else None

    @property
    def history(self):
        return tuple(self._samples)

    def ingest(self, snapshot):
        if not isinstance(snapshot, UsageSnapshot) or snapshot.scope != self.scope:
            raise ContractError('foreign observation')
        if self.latest is not None:
            if snapshot == self.latest:
                return False
            if snapshot.received_at <= self.latest.received_at:
                raise ContractError('out-of-order observation')
        for w in snapshot.windows:
            old = self._watermarks.get(w.window_id)
            if old is not None and (w.measured_at < old.measured_at or w.measured_at == old.measured_at and w != old):
                raise ContractError('regressed or conflicting measurement')
        # Unknown extra IDs invalidate coverage without unbounded watermark growth.
        self._watermarks.update((w.window_id, w) for w in snapshot.windows if w.window_id in self.expected)
        self._samples.append(snapshot)
        return True

    @property
    def next_poll_at(self):
        """Earliest allowed claim, or None when no read has been claimed."""
        return None if self._last_poll is None else self._last_poll + self.min_poll_interval

    def poll_due(self, now):
        timestamp(now)
        return self._last_poll is None or now >= self._last_poll + self.min_poll_interval

    def claim_poll(self, now):
        if not self.poll_due(now):
            return False
        self._last_poll = now
        return True

    def issues(self, now, *, simulation=True):
        timestamp(now)
        if type(simulation) is not bool:
            raise ContractError('invalid observation mode')
        s = self.latest
        if s is None:
            return ('missing-snapshot',)
        issues = set()
        if s.support != (Support.MOCKED if simulation else Support.VERIFIED):
            issues.add('observation-unavailable')
        if not s.coverage_complete or {w.window_id for w in s.windows} != self.expected:
            issues.add('incomplete-coverage')
        if now < s.received_at or now - s.received_at > self.max_age:
            issues.add('stale-or-future-snapshot')
        for w in s.windows:
            if now < w.measured_at or now - w.measured_at > self.max_age:
                issues.add('stale-or-future-window')
            if w.reset_at is not None and now >= w.reset_at:
                issues.add('reset-needs-observation')
            if w.remaining is None or w.error is None:
                issues.add('unknown-quantity-or-precision')
        return tuple(sorted(issues))
