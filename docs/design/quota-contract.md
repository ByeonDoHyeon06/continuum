# Quota observation and predictive reserve contract (M2.1–M2.2)

Status: offline candidate, locally tested. No provider adapter, host observer loop, live pause, or scheduling is implemented in this slice.

## Observation contract

- QuotaScope identifies a logical provider/account/model/source stream. Scope references are opaque, not credentials. A scope must explicitly include all applicable account-wide and model-specific windows in its expected inventory. Do not infer coverage from returned windows alone.
- Window contains window_id, unit, measured_at, remaining, capacity, absolute measurement error, optional reset_at and reported exhaustion. Values are exact nonnegative integers or fractions in the declared quota unit; percentages use 0–100 percentage points, not token counts. An adapter must explicitly normalize provider decimals without binary floating-point coercion. Context length is not a quota window. Unknown quantity/error is None, not zero. Capacity may be unknown for non-percent windows. A provider-native unit identifier must be interpreted consistently by its adapter; do not convert or compare unrelated units.
- UsageSnapshot separates receipt time from measurement time, support status, coverage assertion, and actual window set. ObservationBuffer has a fixed independent expected inventory, configurable max age, bounded history and per-window watermarks. Missing/extra windows, incomplete coverage, unsupported capability, stale/future data, unknown quantity/precision, and elapsed reset estimates invalidate eligibility. Duplicate observations are no-ops; out-of-order/conflicting measurements are rejected. Refreshing receipt time without refreshing the measurement does not refresh freshness.
- claim_poll is a deterministic minimum-interval gate for a caller's read attempts (including failed attempts). There is no busy loop, timer, network call or background job. A single logical caller serializes buffer access; this is not a concurrent polling lock. Caller timestamps are injected UTC seconds, not trusted clock evidence. M2.3 implements offline failure classification and backoff; a real adapter must establish source freshness, scope and completeness.
- Support.MOCKED is accepted by the current reserve policy; even an asserted VERIFIED value cannot activate that policy in live mode. Support values alone do not authenticate provider evidence.

## Reserve candidate

Every applicable window requires a WindowCost in that window's original unit: bounded handoff, safe-boundary and next indivisible operation estimates. A missing, duplicated or mismatched estimate produces UNKNOWN. Estimates are supplied by a trusted synthetic caller, not measured by this implementation. No model call is used to obtain or evaluate them.

For each fresh window:

1. Available lower estimate = max(0, remaining − absolute measurement error).
2. Base cost = handoff + boundary.
3. With enough compatible adjacent observations, take the nearest-rank upper empirical consumption-rate quantile. A rate is (older remaining − newer remaining + both absolute measurement errors) / elapsed seconds. Use only contiguous complete mocked snapshots, identical units/capacity/reset identity and nonincreasing remaining; do not learn across resets, upward corrections, missing data or unsupported observations. Repeated measurement timestamps do not add samples. Margin = rate × (measurement age + forecast horizon); reserve = base cost + margin.
4. Cold start: reserve = max(base cost, capacity × cold fraction); margin = reserve − base cost. Without capacity or enough compatible history, return UNKNOWN. Defaults of 10%, 90th percentile, three intervals, and 30-second forecast horizon are experimental, configurable inputs, not calibrated guarantees.
5. Drain when available <= reserve + next-operation cost. A reported exhausted window yields WAIT. Only if all windows have a bounded finish estimate with an evidence reference, and each fits strictly within available after margin, may the policy prefer finishing over draining. Finish means all remaining required work/verification, not skipping tests or reducing reasoning.

Aggregate precedence for fresh complete data and matching costs: WAIT > UNKNOWN > all-windows bounded-finish exception > DRAIN > ALLOW. Invalid snapshot coverage/freshness is UNKNOWN before aggregation. Each window reports its unit, lower available, reserve, margin, next-operation cost, sample count, method and local decision. Decisions are advisory: ALLOW does not grant host execution or override scope/approval; DRAIN does not itself interrupt anything; WAIT does not schedule a wake. No model/setting/account substitution.

An empirical percentile on small samples is not a statistical confidence bound, and cached or sparse provider telemetry may hide bursts/shared account consumption. Cold-start floors and finish estimates can be wrong. Do not claim guaranteed safe handoff, real-world savings or predictive superiority. M2.3 adds [reset/recheck and bounded backoff](eligibility-contract.md). M2.4 adds [synthetic first-stop replay](replay-contract.md) against fixed/reactive baselines, including adverse traces. Adaptive does not outperform fixed 15% on the generated baseline; [M2.5 calibration](calibration-contract.md) also found no qualifying replacement. Existing parameters remain uncalibrated experimental defaults, not an accepted real-world policy. Preserve the real-source validation gate.

See [usage policy](usage-policy.md), [M2 plan](../milestones/m2-reserve.md) and [test evidence](../../evidence/m2/quota-reserve.md).
