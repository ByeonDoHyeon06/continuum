# M2 — Quota observation and adaptive reserve

Status: offline review complete; live gate remains open. Depends on: merged M1 offline gate (PR #13).

## Work packages

- M2.1 — Offline contract implemented and locally tested: unit-preserving UsageSnapshot, independent expected window inventory, per-window freshness, bounded observation history/watermarks and minimum poll interval gate. Actual host observation loop and real provider telemetry remain gated.
- M2.2 — Offline candidate implemented and locally tested: deterministic per-window cold-start reserve, recent empirical upper quantile, precision/age margin, bounded cost inputs, all-window aggregation and bounded-finish exception. Defaults are experimental; actual estimates/calibration and comparative evidence pending.
- M2.3 — Offline candidate implemented and locally tested: UTC next-check hints across limiting windows, fresh re-observation, single in-flight probe ticket, classified failure, bounded exponential backoff/jitter, retry/timeout/deadline limits and stale-ticket rejection. No durable scheduler or real quota read. See [eligibility contract](../design/eligibility-contract.md).
- M2.4 — Offline first-interruption replay implemented and tested: 12 named and 120 seeded traces, five policies (reactive, fixed 5/10/15%, adaptive), separate ground truth and observed telemetry, modeled handoff cost, burst/external demand, overlapping resets, missing/delayed data and polling bound. 660 runs; adaptive does not beat fixed 15% on stress traces. See [replay contract](../design/replay-contract.md).
- M2.5 — Calibration experiment performed; no-go for adopting a new default. 72 configurations on 120 training traces, separate 240 held-out traces, native-unit pause totals, observer CPU/allocation profiling. Zero configurations meet the practical training gate; selected diagnostic also fails holdout. Defaults preserved. [Evidence](../../evidence/m2/calibration.md). Next: redesign or explicitly accept a fallback and revisit using fresh evidence; live gate remains open.

- M2.6 — Owner-approved predictive reserve redesign: separate time-to-quota from time-to-completion, using historical task metadata without model calls.
  - M2.6a — Implemented and locally tested: bounded duration samples including right-censoring, same-reset quota runway, conditional empirical completion interval, explicit simulation advisor, 480 held-out cases; no policy improvement or default change.
  - M2.6b — Implemented and locally tested: phase-conditioned censored cohort and joint native-window residual-demand/time prediction, telemetry-age margin separated from future cost, next-operation error guard, cold-start abstention. 900 archive tasks, 480 new evaluation cases including shifted phase duration. 17 overrides; limited first-stop gains, neither adoption gate passed. See [context ETA contract](../design/context-eta-contract.md).
  - M2.6c — Offline multi-cycle experiment implemented and locally tested: common M2.3 recheck, independent wall demand, assumed checkpoint/recovery costs, bounded redo and native-zero-loss control. 240 fresh tasks, seven policies, 1,680 runs; all complete, context ETA saves 1.44% elapsed versus fixed 15% but fails both 5% screens. Local advisor CPU profile recorded; actual quality/overhead and live gate unverified. No policy adoption. See [contract](../design/multicycle-contract.md).

- M2.7 — Owner-approved baseline + shadow integration preparation after PR #16. No live-policy adoption.
  - M2.7a — Implemented and locally tested: separate configurable fixed reserve candidate (provisional 15%) and opt-in synthetic Context ETA diagnostics. Predictor never supplies an execution decision; earlier defaults remain unchanged. [Contract](../design/shadow-contract.md).
  - M2.7b — Implemented and locally tested offline: separate opt-in synthetic SQLite learning journal, exact profile/generation, active time, native-unit observations, shadow forecast linkage, censoring, revision checks, restart, duration export and confirmed deletion/retention. No real collector or predictor integration. [Contract](../design/learning-contract.md).
  - M2.7c — Partial. The Python one-shot read-only diagnostic passed mock tests and returned real quota data on Codex CLI 0.172.0. Measurement timestamp, precision, identity binding, coverage and recovery are still unverified. See the [contract](../design/codex-telemetry-contract.md) and [Phase A evidence](../../evidence/live/phase-a/report.md).
  - M2.7d — Offline review complete: explicit fixed policy selection in recheck, synthetic lifecycle/shadow/learning composition, and [offline/live disposition](../design/m2-offline-disposition.md). M3.1 offline next after PR #17 merge; live telemetry/resource evidence and live policy adoption remain blocked.

## Implementation evidence

172/172 local tests passed: 167 prior regression, 5 integration review. [M2.7d evidence](../../evidence/m2/integration-review.md). [M2.7c evidence](../../evidence/m2/codex-telemetry.md). [M2.7b evidence](../../evidence/m2/learning.md). See [M2.7a evidence](../../evidence/m2/shadow.md). [M2.6c evidence](../../evidence/m2/multicycle.md). [M2.6b evidence](../../evidence/m2/context-eta.md): 2,880 matched runs across 480 new traces. [M2.6a evidence](../../evidence/m2/eta-redesign.md): 2,880 matched synthetic runs, zero ETA overrides. See [M2.4 baseline](../../evidence/m2/replay.md). See [M2.3 evidence](../../evidence/m2/eligibility.md). See [quota contract](../design/quota-contract.md) and [evidence](../../evidence/m2/quota-reserve.md). The code is a simulation-only observation/policy layer with no external I/O. Synthetic first-stop replay and calibration are implemented; the calibration acceptance gate failed. Synthetic multi-cycle task continuation is now tested; actual quota reads, accepted policy and live observer resource measurement remain pending. The original M2 live milestone exit remains open; offline scope review is complete, not a live pass.

## Verification and gate

- [ ] Observer and policy issue zero model inference calls.
- [ ] No unit conflation or false certainty from missing/reset data; unsafe mode explicitly unavailable.
- [x] Offline replay tests demonstrate deterministic decisions and bounded polling (no live observer loop).
- [ ] Reserve never forces reduced reasoning, model change or skipped required verification.
- [ ] Comparative traces, uncertainty and local profiling recorded in M2.4–M2.5; no new threshold justified for adoption. M2.6a evaluated without improvement; M2.6b limited gains, M2.6c below paired elapsed-time screen; offline research no-go. Owner approved baseline/shadow direction; M2.7a provisional offline baseline is implemented. Synthetic durable learning metadata and explicit fixed recheck integrated in a test harness. Offline disposition recorded; live policy/telemetry adoption remains pending (do not mark passed).
- [ ] At least one verified telemetry source from M0 is exercised in a bounded integration test.

Contract: [usage policy](../design/usage-policy.md).
