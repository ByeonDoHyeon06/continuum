# M2 — Quota observation and adaptive reserve

Status: planned. Depends on: M1.

## Work packages

- M2.1 — Implement unit-preserving UsageSnapshot and capability/freshness semantics; event-driven observation or bounded polling.
- M2.2 — Build deterministic reserve policy with conservative cold-start threshold, recent rate/quantile estimation, checkpoint and safe-boundary estimates, confidence margin, and multiple-window evaluation.
- M2.3 — Implement next-eligibility calculation with UTC, stale/unknown data handling, bounded backoff and no-inference quota checks.
- M2.4 — Develop quota trace replay and simulated provider (bursts, delayed updates, competing sessions, overlapping windows). Compare fixed thresholds, adaptive reserve and reactive baseline.
- M2.5 — Record false-pause, forced-exhaustion, unused quota and observer resource costs; tune policy from evidence, not arbitrary percentages.

## Verification and gate

- [ ] Observer and policy issue zero model inference calls.
- [ ] No unit conflation or false certainty from missing/reset data; unsafe mode explicitly unavailable.
- [ ] Replay tests demonstrate deterministic decisions and no busy polling.
- [ ] Reserve never forces reduced reasoning, model change or skipped required verification.
- [ ] Comparative traces and uncertainty are reported; thresholds are configurable and justified.
- [ ] At least one verified telemetry source from M0 is exercised in a bounded integration test.

Contract: [usage policy](../design/usage-policy.md).
