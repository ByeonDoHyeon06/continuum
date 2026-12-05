# Baseline and shadow predictor separation (M2.7)

Status: owner-approved direction after PR #16 review; M2.7a–b offline implementation only. Neither live policy adoption nor actual collection of personal task history is enabled.

## Policy disposition

M2.6c did not meet its comparative gates. Stop tuning the synthetic predictor as the primary path. Use a simple, inspectable fixed reserve as a **provisional offline integration baseline**. Retain reserve.py, the experimental ETA models and their evidence unchanged. Do not promote an experimental prediction into live execution authority. Unsupported/unknown live observations leave managed operation unavailable; native/reactive/manual continuation remains a future adapter capability, not an automatic fallback implemented here.

BaselineConfig defaults to 15% solely to match the earlier fixed comparator; it is not an empirically safe production threshold. Per applicable window, require complete fresh mocked observation, a known capacity, matching cost units, and explicit handoff, safe-boundary and next-operation estimates. Available = max(0, remaining - measurement error); reserve = max(capacity * fraction, handoff + boundary). Drain if available <= reserve + next-operation cost. No future reset credit, no finish-estimate bypass of this provisional fixed floor. Aggregate WAIT > UNKNOWN > DRAIN > ALLOW after complete observation and cost validation; missing, unsupported, stale, reset-elapsed or live-asserted data returns UNKNOWN. Measurements within the accepted freshness interval may still hide shared-account consumption or bursts; this simple baseline does not model additional age-dependent risk. The 15% parameter and synthetic cost inputs must not be represented as validated live safety margins.

The new evaluate_baseline entrypoint is separate from reserve.evaluate; neither the existing eligibility planner nor a real task controller is rewired in this slice. Neither API grants permission to execute, pause, resume or schedule.

## Shadow diagnostics

The controller-facing baseline entrypoint imports no predictor. A separate, explicitly invoked inspect_shadow API is off by default and accepts only synthetic fake: scope, the exact configured TimingProfile/PhaseHistory, and a mocked baseline DRAIN. Other decisions are not reconsidered. Recompute the baseline for the same observation/cost/config/time inputs; caller must serialize access to the in-memory observation buffer. Shadow uses the existing Context ETA advisor without modifying its thresholds. It returns only a versioned diagnostic status, allowlisted reason, time, bounded cohort/fit counts and would_continue indicator, never a ReserveDecision or launch receipt. No task, phase, account, session, config or raw exception text appears in the report. Predictor exceptions or malformed results return ERROR with no recommendation. An integrating caller must consume baseline output only for actual decisions; diagnostic invocation is optional, outside the action path, and must not be treated as an authorization channel. The diagnostic itself has no persistence or live integration; M2.7b adds a separate synthetic-only [learning journal](learning-contract.md). No background worker, external request or actual user-history collection is present.

A positive shadow result is a counterfactual hypothesis, not proof that a stopped task would have finished without interruption. A future measurement layer must join forecasts with observed outcomes when identifiable, retain censored outcomes separately, and not fabricate counterfactual success for tasks paused by the baseline.

## Next packages

- M2.7a: baseline/diagnostic API separation and isolation tests (implemented).
- M2.7b: [local learning journal](learning-contract.md) implemented and locally tested with synthetic data, including exact scope, restart, active time, native-unit observations, forecast linkage, censoring and confirmed deletion/retention. Full training/operation-cost provenance, actual personal history, trustworthy phase capture and authenticated host evidence remain gated.
- M2.7c: bounded read-only telemetry validation, starting with the existing controller-owned Codex App Server M0 probe. Check installed binary, supported protocol, signed-in user authorization, coverage, precision, timestamp/freshness and actual reset semantics. No inference, session start, background scheduling or actual task interception. Only verified capabilities may enter live adapters. If host is unavailable, document the blocker and keep the gate open.
- M2.7d: review measured telemetry/overhead and integration policy, decide whether to close the M2 gate or explicitly narrow the milestone scope. M3 and release gates are not waived.

See [evidence](../../evidence/m2/shadow.md), [M0 probe](../research/m0-codex-read-probe.md) and [multi-cycle results](multicycle-contract.md).
