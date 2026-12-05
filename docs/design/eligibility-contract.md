# Quota recheck and bounded retry contract (M2.3)

Status: offline candidate, locally tested. No real provider, scheduler, task mutation or background polling.

## Episode

EligibilityPlanner binds a single caller's observation buffer, applicable window inventory, per-window operation costs, reserve policy, opaque jitter seed, UTC start and exclusive deadline. It uses the existing deterministic reserve policy. The phases are WAITING, PROBING, READY and BLOCKED. Even an initially eligible sample requires a new observation before READY.

- WAITING stores the earliest plausible next read. For a complete, fresh, matched-unit DRAIN/WAIT result, consider only limiting windows and take the latest known reset hint. Unknown resets do not prove recovery. Invalid/stale/incomplete observations have no reset hint. The minimum observation polling interval is always enforced.
- claim(now) returns a single in-flight ProbeTicket only when due and within the deadline. It captures the previous receipt and measurement timestamps, attempt count and exclusive probe expiry. An early, duplicate or terminal claim does not initiate a read.
- The trusted synthetic caller supplies telemetry in the observation buffer and resolves the same ticket. Receipt time must advance and be at or after claim time; every window measurement must be at or after claim time and newer than its prior measurement. The existing inventory, capability, freshness and unit guards also apply. A new receipt containing cached measurements is insufficient. The caller must correlate observations to the read; there is no authenticated provider response binding.
- READY requires a fresh, complete ALLOW decision with no classified failure before the exclusive episode/probe deadlines. It is a point-in-time advisory quota result, not authority to resume or launch. A real controller must revalidate quota, exact session, scope, ownership and approvals before execution.
- BLOCKED ends the episode; no automatic account/model/setting change, renewed episode or new task. Caller-driven expire(now) handles unresolved probe timeout or waiting deadline expiry. Late or foreign tickets are rejected. Backward UTC time is rejected rather than shortening a wait.

## Retry semantics

Transient transport/quota failures, unknown coverage, stale measurements, nonrecovered windows and probe timeout use capped exponential delay and deterministic nonnegative jitter. For failed attempt k:

    base = min(max_delay, base_delay * 2^(k-1))
    jitter = hash(seed, k) mod (min(max_jitter, max_delay-base)+1)
    next_check = max(now+base+jitter, known limiting reset hint,
                     provider retry-after UTC, minimum poll time)

Reset and retry-after hints may exceed the exponential cap, but cannot cross the episode deadline. A hint is never a guarantee of eligibility. If a reset is unknown, use bounded retry; if some limiting resets are known, the latest known hint conservatively delays the next read. This may wait longer than necessary when quota recovers earlier; compare during trace replay.

Default experimental settings: 10-second base, 300-second retry cap, up to 5 seconds jitter, eight claimed reads, 30-second probe timeout. Counts refer to local quota-read attempts, not task execution attempts. Auth/approval/unsupported/permanent failures block without retry. A fresh ALLOW sample cannot override a classified failure. Unit mismatch blocks; missing or incomplete data retries within the bounded budget. An asserted VERIFIED capability is not accepted by the offline reserve path.

## Integration limits

This is a single-caller in-memory episode, not durable scheduling or a concurrency primitive. The caller supplies simulated UTC time, invokes claims and timeout processing, and owns any actual read/transport timeout in a future verified adapter. There is no background loop, sleep, network or model inference. An expired/abandoned transport must be reconciled by the future host; this planner only rejects its late ticket. M4 must persist and fence retry/scheduler state across restart, coordinate overlapping readers and account-wide usage, and recheck live telemetry before launch. M2.4 [first-stop replay](replay-contract.md) compares reserve policies but does not yet exercise recheck episodes after interruption. M2.5 first-stop calibration was performed with no qualifying policy; integrated post-stop eligibility replay remains pending. See [evidence](../../evidence/m2/eligibility.md).

## M2.7d policy consistency

EligibilityPlanner may explicitly select BaselineConfig for both initial reset hints and subsequent fresh-probe decisions. Omitting it preserves the prior adaptive behavior and replay evidence. An explicit fixed config cannot be combined with a nondefault adaptive config. This remains a synthetic single-caller advisory planner, not a durable policy/authority binding or live integration. See [offline disposition](m2-offline-disposition.md).

## M4.3 durable integration

[Quota coordinator](quota-recheck-contract.md) shares the deterministic retry_delay formula with the prior in-memory planner and uses the explicit fixed baseline for fresh mocked observations. Durable claimed attempts, timeout and reset-hint deferral are composed with the existing lease transaction. This is not a live observer or account-wide throttling mechanism; earlier experimental adaptive defaults remain unchanged.
