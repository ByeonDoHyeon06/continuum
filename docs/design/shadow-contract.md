# Baseline and shadow predictor separation (M2.7)

Status: owner-approved direction after PR #16 review; M2.7a–d offline implementation and review; live diagnostic blocked. Neither live policy adoption nor actual collection of personal task history is enabled.

## Policy disposition

M2.6c did not meet its comparative gates. Stop tuning the synthetic predictor as the primary path. Use a simple, inspectable fixed reserve as a **provisional offline integration baseline**. Retain reserve.py, the experimental ETA models and their evidence unchanged. Do not promote an experimental prediction into live execution authority. Unsupported/unknown live observations leave managed operation unavailable; native/reactive/manual continuation remains a future adapter capability, not an automatic fallback implemented here.

BaselineConfig defaults to 15% solely to match the earlier fixed comparator; it is not an empirically safe production threshold. Per applicable window, require complete fresh mocked observation, a known capacity, matching cost units, and explicit handoff, safe-boundary and next-operation estimates. Available = max(0, remaining - measurement error); reserve = max(capacity * fraction, handoff + boundary). Drain if available <= reserve + next-operation cost. No future reset credit, no finish-estimate bypass of this provisional fixed floor. Aggregate WAIT > UNKNOWN > DRAIN > ALLOW after complete observation and cost validation; missing, unsupported, stale, reset-elapsed or live-asserted data returns UNKNOWN. Measurements within the accepted freshness interval may still hide shared-account consumption or bursts; this simple baseline does not model additional age-dependent risk. The 15% parameter and synthetic cost inputs must not be represented as validated live safety margins.

The new evaluate_baseline entrypoint is separate from reserve.evaluate; M2.7d adds explicit BaselineConfig selection to the eligibility planner while preserving its historical adaptive default. No real task controller is wired. Neither API grants permission to execute, pause, resume or schedule.

## Shadow diagnostics

The controller-facing baseline entrypoint imports no predictor. A separate, explicitly invoked inspect_shadow API is off by default and accepts only synthetic fake: scope, the exact configured TimingProfile/PhaseHistory, and a mocked baseline DRAIN. Other decisions are not reconsidered. Recompute the baseline for the same observation/cost/config/time inputs; caller must serialize access to the in-memory observation buffer. Shadow uses the existing Context ETA advisor without modifying its thresholds. It returns only a versioned diagnostic status, allowlisted reason, time, bounded cohort/fit counts and would_continue indicator, never a ReserveDecision or launch receipt. No task, phase, account, session, config or raw exception text appears in the report. Predictor exceptions or malformed results return ERROR with no recommendation. An integrating caller must consume baseline output only for actual decisions; diagnostic invocation is optional, outside the action path, and must not be treated as an authorization channel. The diagnostic itself has no persistence or live integration; M2.7b adds a separate synthetic-only [learning journal](learning-contract.md). No background worker, external request or actual user-history collection is present.

A positive shadow result is a counterfactual hypothesis, not proof that a stopped task would have finished without interruption. A future measurement layer must join forecasts with observed outcomes when identifiable, retain censored outcomes separately, and not fabricate counterfactual success for tasks paused by the baseline.

## Next packages

- M2.7a: baseline/diagnostic API separation and isolation tests (implemented).
- M2.7b: [local learning journal](learning-contract.md) implemented and locally tested with synthetic data, including exact scope, restart, active time, native-unit observations, forecast linkage, censoring and confirmed deletion/retention. Full training/operation-cost provenance, actual personal history, trustworthy phase capture and authenticated host evidence remain gated.
- M2.7c: separate Python [read-only diagnostic](codex-telemetry-contract.md) implemented and fake-child tested. Explicit host read blocked: Codex binary unavailable. No live telemetry, account/model binding, freshness or precision verified. Keep gate open; no executable snapshot, inference, session start or background scheduling.
- M2.7d: [offline integration review](m2-offline-disposition.md) completed with synthetic tests and a live blocker. M3.1 offline may begin after PR #17 merge; original live and release gates are not waived.

See [evidence](../../evidence/m2/shadow.md), [M0 probe](../research/m0-codex-read-probe.md) and [multi-cycle results](multicycle-contract.md).
