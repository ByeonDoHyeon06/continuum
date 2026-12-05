# M2 — Quota observation and adaptive reserve

Status: in progress (offline only). Depends on: merged M1 offline gate (PR #13).

## Work packages

- M2.1 — Offline contract implemented and locally tested: unit-preserving UsageSnapshot, independent expected window inventory, per-window freshness, bounded observation history/watermarks and minimum poll interval gate. Actual host observation loop and real provider telemetry remain gated.
- M2.2 — Offline candidate implemented and locally tested: deterministic per-window cold-start reserve, recent empirical upper quantile, precision/age margin, bounded cost inputs, all-window aggregation and bounded-finish exception. Defaults are experimental; actual estimates/calibration and comparative evidence pending.
- M2.3 — Offline candidate implemented and locally tested: UTC next-check hints across limiting windows, fresh re-observation, single in-flight probe ticket, classified failure, bounded exponential backoff/jitter, retry/timeout/deadline limits and stale-ticket rejection. No durable scheduler or real quota read. See [eligibility contract](../design/eligibility-contract.md).
- M2.4 — Develop quota trace replay and simulated provider (bursts, delayed updates, competing sessions, overlapping windows). Compare fixed thresholds, adaptive reserve and reactive baseline.
- M2.5 — Record false-pause, forced-exhaustion, unused quota and observer resource costs; tune policy from evidence, not arbitrary percentages.

## Implementation evidence

88/88 local tests passed: 55 M1 regression, 8 usage, 10 reserve, 15 eligibility. See [M2.3 evidence](../../evidence/m2/eligibility.md). See [quota contract](../design/quota-contract.md) and [evidence](../../evidence/m2/quota-reserve.md). The code is a simulation-only observation/policy layer with no external I/O. No full replay or actual quota read; all milestone exit gates remain open until integrated verification.

## Verification and gate

- [ ] Observer and policy issue zero model inference calls.
- [ ] No unit conflation or false certainty from missing/reset data; unsafe mode explicitly unavailable.
- [ ] Replay tests demonstrate deterministic decisions and no busy polling.
- [ ] Reserve never forces reduced reasoning, model change or skipped required verification.
- [ ] Comparative traces and uncertainty are reported; thresholds are configurable and justified.
- [ ] At least one verified telemetry source from M0 is exercised in a bounded integration test.

Contract: [usage policy](../design/usage-policy.md).
