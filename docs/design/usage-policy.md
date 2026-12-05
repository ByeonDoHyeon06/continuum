# Usage observation and predictive reserve

## Semantics

Quota is not synonymous with context-window tokens. Provider limits may use rolling time windows, weighted credits, request counts, model-specific or account-wide budgets. A context-window threshold requires a different action (native compaction) and must never be treated as a quota reset.

UsageSnapshot contains provider/account scope, observedAt, source and freshness, relevant windows (unit, capacity/remaining or percentage when known, reset timestamp, precision), and uncertainty/availability status. Preserve original units; never convert percent into a token count without a documented conversion. Track multiple limiting windows and concurrent consumption.

## Reserve policy

Goal: retain the minimum capacity needed for a safe boundary, handoff, and uncertainty margin, without unnecessarily delaying completion.

Candidate rule per compatible window:
    reserve = estimated handoff cost + safe-boundary cost + observation/forecast margin
    trigger drain when remaining <= reserve + risk of the next indivisible operation

Estimate using observed consumption, conservative upper quantiles, update lag and operation class, with explicit cold-start policy. Where reliable cost prediction is unavailable, use conservative configurable thresholds; 5–15% is an experiment range, not a universal constant. Reserve is a trigger threshold, not a promise of future capacity. Bound the handoff and do not start a new high-cost action if it threatens the remaining reserve. If completion at the current safe boundary is supported by evidence and fits, do not pause just because a threshold was reached. Never suppress model reasoning or verification to fit a quota.

Observe provider events when available; otherwise bounded polling outside the model. Avoid busy-looping and respect provider rate limits. Account for shared usage by other sessions. Missing/stale snapshots -> UNKNOWN, no false precise prediction. If no supported observation surface exists, offer reactive/manual fallback and label proactive mode unavailable.

## Wake policy

Determine the next plausible eligibility time from all limiting windows; if reliable reset times are known and any window is blocked, wait until all applicable windows permit work. At wake, re-observe; if still blocked, reschedule with bounded backoff and jitter. No repeated model calls to probe exhaustion. Distinguish transient transport errors, authentication, quota, required approval and unsupported telemetry. Timezone display is UI only; persist UTC instants and handle clock changes.

## Required tests

Multiple overlapping windows, account consumption from another session, stale events, burst exhaustion, reset without recovery, dynamic thresholds vs fixed thresholds, unknown units, provider/model-specific quota, false positives (premature pause), false negatives (forced exhaustion), and zero additional model calls for observation. Trace replay is a prerequisite for tuning; real account experiments need authorization.

## M2.1–M2.2 implementation update

The offline contracts and reserve candidate are implemented in usage.py and reserve.py. See [quota contract](quota-contract.md) for exact units, expected inventory, measurement freshness, poll gating, empirical quantile, cold-start behavior and limitations. M2.3 offline [eligibility/recheck planner](eligibility-contract.md) is implemented and locally tested; M2.4 first-stop replay and M2.5 [calibration](calibration-contract.md) are performed; no qualifying adaptive replacement was found. M2.6a [dual-time ETA](eta-contract.md) adds an explicitly experimental completion-history advisor and a separate quota-runway estimate. It does not change the default policy; the first evaluation found no improvement. M2.6b [context ETA](context-eta-contract.md) separates telemetry lag from future joint demand and uses current phase signals. Limited synthetic gains do not meet the unchanged adoption gate. M2.6c [multi-cycle evaluation](multicycle-contract.md) completed offline; limited elapsed-time gains do not meet the new 5% paired time screen. No default change. The policy gate remains open. No real telemetry is verified.

## M2.7 disposition

Following owner review of PR #16, [baseline and shadow separation](shadow-contract.md) prepares a simple provisional offline fixed policy and optional independent predictor diagnostics. The prior research algorithms and evidence are preserved. No new live safety claim, no live default change and no collection of real history. The [synthetic local learning journal](learning-contract.md) is now implemented and tested. Verified telemetry and live collection/quality gates remain open.
