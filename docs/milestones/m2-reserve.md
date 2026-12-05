# M2 — Quota observation and adaptive reserve

Status: in progress (offline only). Depends on: merged M1 offline gate (PR #13).

## Work packages

- M2.1 — Offline contract implemented and locally tested: unit-preserving UsageSnapshot, independent expected window inventory, per-window freshness, bounded observation history/watermarks and minimum poll interval gate. Actual host observation loop and real provider telemetry remain gated.
- M2.2 — Offline candidate implemented and locally tested: deterministic per-window cold-start reserve, recent empirical upper quantile, precision/age margin, bounded cost inputs, all-window aggregation and bounded-finish exception. Defaults are experimental; actual estimates/calibration and comparative evidence pending.
- M2.3 — Offline candidate implemented and locally tested: UTC next-check hints across limiting windows, fresh re-observation, single in-flight probe ticket, classified failure, bounded exponential backoff/jitter, retry/timeout/deadline limits and stale-ticket rejection. No durable scheduler or real quota read. See [eligibility contract](../design/eligibility-contract.md).
- M2.4 — Offline first-interruption replay implemented and tested: 12 named and 120 seeded traces, five policies (reactive, fixed 5/10/15%, adaptive), separate ground truth and observed telemetry, modeled handoff cost, burst/external demand, overlapping resets, missing/delayed data and polling bound. 660 runs; adaptive does not beat fixed 15% on stress traces. See [replay contract](../design/replay-contract.md).
- M2.5 — Calibration experiment performed; no-go for adopting a new default. 72 configurations on 120 training traces, separate 240 held-out traces, native-unit pause totals, observer CPU/allocation profiling. Zero configurations meet the practical training gate; selected diagnostic also fails holdout. Defaults preserved. [Evidence](../../evidence/m2/calibration.md). Next: redesign or explicitly accept a fallback and revisit using fresh evidence; live gate remains open.

## Implementation evidence

106/106 local tests passed: 55 M1 regression, 8 usage, 10 reserve, 15 eligibility, 11 replay, 7 calibration. See [M2.4 baseline](../../evidence/m2/replay.md). See [M2.3 evidence](../../evidence/m2/eligibility.md). See [quota contract](../design/quota-contract.md) and [evidence](../../evidence/m2/quota-reserve.md). The code is a simulation-only observation/policy layer with no external I/O. Synthetic first-stop replay and calibration are implemented; the calibration acceptance gate failed. Full task continuation, actual quota reads, accepted replacement policy and live observer resource measurement remain pending. The M2 milestone exit remains open.

## Verification and gate

- [ ] Observer and policy issue zero model inference calls.
- [ ] No unit conflation or false certainty from missing/reset data; unsafe mode explicitly unavailable.
- [x] Offline replay tests demonstrate deterministic decisions and bounded polling (no live observer loop).
- [ ] Reserve never forces reduced reasoning, model change or skipped required verification.
- [ ] Comparative traces, uncertainty and local profiling recorded in M2.4–M2.5; no new threshold justified for adoption. Redesign or explicit fallback decision pending (do not mark passed).
- [ ] At least one verified telemetry source from M0 is exercised in a bounded integration test.

Contract: [usage policy](../design/usage-policy.md).
