# M6 — Comparative evaluation and optimization

Status: planned. Depends on: M4–M5.

## Work packages

- M6.1 — Freeze representative workload fixtures, baseline implementations, scoring rubrics, sample-size rationale, primary endpoint and practical thresholds before experiments.
- M6.2 — Run deterministic replay and fault-injection suites against native/manual/reactive and proactive modes.
- M6.3 — Run authorized matched real-environment trials. Measure quota and model tokens separately, normal-path overhead, checkpoint cost, correctness, recovery, rework and end-to-end time.
- M6.4 — Optimize measured bottlenecks (event batching, startup, storage, checkpoint size or policy prediction). Add complexity when evidence supports it; keep model and verification settings unchanged.
- M6.4a — Separately compare explicit transfer against matched manual handoff using identical source/target configurations and acceptance criteria; measure artifact fidelity, rework, management overhead, quality and authority/ownership safety per direction.
- M6.5 — Publish reproducible evidence, negative results and limitations; make a go/no-go decision for stable proactive mode.

## Verification and gate

- [ ] No critical scope/authorization/quality regression, no configuration downgrade.
- [ ] Monitoring uses no extra inference; report absolute and relative overhead including handoff/resume context.
- [ ] Transfer and exact-session resume results reported separately; no unsupported quality equivalence or cross-direction claim.
- [ ] Quality non-inferiority and meaningful continuity advantage evaluated with prespecified methodology and uncertainty.
- [ ] Report unused quota, premature pause, forced stops, failures and native-mode results, not only successes.
- [ ] Independent rerun instructions and sanitized evidence available.
- [ ] If benefit is not demonstrated, redesign/delegate/stop rather than promote to stable.

Contract: [evaluation](../design/evaluation.md).
