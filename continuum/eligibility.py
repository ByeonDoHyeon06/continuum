"""M2.3 bounded offline quota recheck planner. Never launches or schedules I/O."""
from dataclasses import dataclass
from enum import Enum
from hashlib import sha256

from .baseline import BaselineConfig, evaluate_baseline
from .lifecycle import ContractError, Support
from .reserve import Decision, ReserveConfig, WindowCost, evaluate
from .usage import MAX_TIME, ObservationBuffer, ref, timestamp


class Phase(str, Enum):
    WAITING = 'waiting'
    PROBING = 'probing'
    READY = 'ready'
    BLOCKED = 'blocked'


class Failure(str, Enum):
    TRANSPORT = 'transport'
    QUOTA = 'quota'
    AUTHENTICATION = 'authentication'
    APPROVAL = 'approval'
    UNSUPPORTED = 'unsupported'
    PERMANENT = 'permanent'


@dataclass(frozen=True, slots=True)
class RetryConfig:
    base_delay: int = 10
    max_delay: int = 300
    max_jitter: int = 5
    max_attempts: int = 8
    probe_timeout: int = 30

    def __post_init__(self):
        for value in (self.base_delay, self.max_delay, self.max_jitter, self.max_attempts, self.probe_timeout):
            timestamp(value)
        if not 1 <= self.base_delay <= self.max_delay <= 86400 or not 0 <= self.max_jitter <= self.max_delay:
            raise ContractError('invalid retry delay')
        if not 1 <= self.max_attempts <= 64 or not 1 <= self.probe_timeout <= 3600:
            raise ContractError('invalid retry budget')


@dataclass(frozen=True, slots=True)
class Eligibility:
    phase: Phase
    attempts: int
    next_check_at: int | None
    reason: str


@dataclass(frozen=True, slots=True)
class ProbeTicket:
    attempt: int
    started_at: int
    expires_at: int
    prior_received_at: int | None
    prior_measurements: tuple[tuple[str, int], ...]


def retry_delay(config,seed,attempt):
    """Shared bounded deterministic backoff; attempt is one-based."""
    if type(config) is not RetryConfig or type(attempt) is not int or not 1<=attempt<=config.max_attempts:
        raise ContractError('invalid retry attempt')
    ref(seed)
    base=min(config.max_delay,config.base_delay*2**(attempt-1))
    span=min(config.max_jitter,config.max_delay-base)
    entropy=sha256(f'{seed}:{attempt}'.encode('utf-8',errors='surrogatepass')).digest()
    return base+int.from_bytes(entropy[:8],'big')%(span+1)


class EligibilityPlanner:
    """Single-caller, in-memory simulation episode with an exclusive deadline.

    A caller claims a read, supplies fresh observation or classified failure, then
    resolves that exact ticket. No automatic retries, provider calls, timers or
    task mutations. READY is an advisory quota result, not execution authority.
    """
    def __init__(self, buffer: ObservationBuffer, costs: tuple[WindowCost, ...], *,
                 now: int, deadline: int, seed: str, retry: RetryConfig = RetryConfig(),
                 reserve: ReserveConfig = ReserveConfig(), baseline: BaselineConfig | None = None):
        timestamp(now)
        timestamp(deadline)
        ref(seed)
        if not isinstance(buffer, ObservationBuffer) or not isinstance(retry, RetryConfig) or not isinstance(reserve, ReserveConfig):
            raise ContractError('invalid eligibility inputs')
        if baseline is not None and (type(baseline) is not BaselineConfig or reserve != ReserveConfig()):
            raise ContractError('ambiguous or invalid eligibility policy')
        if type(costs) is not tuple or any(not isinstance(c, WindowCost) for c in costs) or len(costs) != len(buffer.expected) or {c.window_id for c in costs} != buffer.expected:
            raise ContractError('invalid cost coverage')
        if now >= deadline:
            raise ContractError('expired eligibility episode')
        self._buffer, self._costs = buffer, costs
        self._deadline, self._seed = deadline, seed
        self._retry, self._reserve = retry, reserve
        self._baseline = baseline
        self._last_time = now
        self._ticket = None
        self._state = Eligibility(Phase.WAITING, 0, now, 'initial-recheck')
        if self._unavailable():
            self._block('observation-unsupported')
        else:
            result = self._evaluate(now)
            self._schedule(now, self._reset_hint(result), 'initial-recheck')

    @property
    def state(self):
        return self._state

    def _time(self, now):
        timestamp(now)
        if now < self._last_time:
            raise ContractError('eligibility clock moved backward')
        self._last_time = now

    def _evaluate(self, now):
        if self._baseline is not None:
            return evaluate_baseline(self._buffer, self._costs, now, self._baseline)
        return evaluate(self._buffer, self._costs, now, self._reserve)

    def _unavailable(self):
        latest = self._buffer.latest
        return latest is not None and latest.support in (Support.UNSUPPORTED, Support.VERIFIED)

    def _block(self, reason):
        self._ticket = None
        self._state = Eligibility(Phase.BLOCKED, self._state.attempts, None, reason)
        return self.state

    def _reset_hint(self, result):
        # Use reset hints only from a valid, complete, matched-unit evaluation.
        if result.decision not in (Decision.DRAIN, Decision.WAIT):
            return None
        limiting = {w.window_id for w in result.windows if w.decision in (Decision.DRAIN, Decision.WAIT)}
        resets = [w.reset_at for w in self._buffer.latest.windows if w.window_id in limiting and w.reset_at is not None]
        return max(resets, default=None)

    def _schedule(self, earliest, hint, reason):
        due = max(earliest, hint or 0, self._buffer.next_poll_at or 0)
        if self._state.attempts >= self._retry.max_attempts:
            return self._block('retry-budget-exhausted')
        if due >= self._deadline or due > MAX_TIME:
            return self._block('deadline-before-next-check')
        self._state = Eligibility(Phase.WAITING, self._state.attempts, due, reason)
        return self.state

    def _backoff(self, now, hint, reason):
        attempts = self._state.attempts
        delay = retry_delay(self._retry,self._seed,attempts)
        return self._schedule(now + delay, hint, reason)

    def claim(self, now):
        """Claim at most one due synthetic read; None means no read authorized."""
        self._time(now)
        if self.state.phase != Phase.WAITING:
            return None
        if now >= self._deadline:
            self._block('deadline-expired')
            return None
        if self._unavailable():
            self._block('observation-unsupported')
            return None
        if now < self.state.next_check_at:
            return None
        if not self._buffer.claim_poll(now):
            self._schedule(now, None, 'poll-throttled')
            return None
        before = self._buffer.latest
        ticket = ProbeTicket(self.state.attempts + 1, now, min(self._deadline, now + self._retry.probe_timeout),
                             before.received_at if before else None,
                             tuple(sorted((w.window_id, w.measured_at) for w in before.windows)) if before else ())
        self._ticket = ticket
        self._state = Eligibility(Phase.PROBING, ticket.attempt, None, 'read-claimed')
        return ticket

    def expire(self, now):
        """Caller-driven timeout processing; no timer or automatic I/O."""
        self._time(now)
        if self.state.phase == Phase.PROBING and now >= self._ticket.expires_at:
            return self.resolve(self._ticket, now, failure=Failure.TRANSPORT)
        if self.state.phase == Phase.WAITING and now >= self._deadline:
            return self._block('deadline-expired')
        return self.state

    def _fresh_for(self, ticket, now):
        latest = self._buffer.latest
        previous = dict(ticket.prior_measurements)
        return (latest is not None and ticket.started_at <= latest.received_at <= now
                and (ticket.prior_received_at is None or latest.received_at > ticket.prior_received_at)
                and all(ticket.started_at <= w.measured_at and w.measured_at > previous.get(w.window_id, -1) for w in latest.windows))

    def resolve(self, ticket, now, *, failure=None, retry_after=None):
        """Resolve the exact in-flight ticket using already-ingested telemetry."""
        if self.state.phase != Phase.PROBING or ticket is not self._ticket:
            raise ContractError('stale or foreign probe ticket')
        if failure is not None and not isinstance(failure, Failure):
            raise ContractError('invalid probe failure')
        if retry_after is not None:
            timestamp(retry_after)
            if failure not in (Failure.QUOTA, Failure.TRANSPORT):
                raise ContractError('retry-after requires transient failure')
        self._time(now)
        self._ticket = None
        if now >= self._deadline:
            return self._block('deadline-expired')
        if failure in (Failure.AUTHENTICATION, Failure.APPROVAL, Failure.UNSUPPORTED, Failure.PERMANENT):
            return self._block(failure.value)
        if self._unavailable():
            return self._block('observation-unsupported')
        if now >= ticket.expires_at:
            return self._backoff(now, retry_after, 'probe-timeout')
        if not self._fresh_for(ticket, now):
            return self._backoff(now, retry_after, failure.value if failure else 'fresh-observation-required')
        result = self._evaluate(now)
        hint = max(self._reset_hint(result) or 0, retry_after or 0)
        if failure is not None:
            return self._backoff(now, hint, failure.value)
        if result.decision == Decision.ALLOW:
            self._state = Eligibility(Phase.READY, self.state.attempts, None, 'fresh-quota-eligible')
            return self.state
        if 'cost-unit-mismatch' in result.reasons:
            return self._block('cost-unit-mismatch')
        return self._backoff(now, hint, result.decision.value)
