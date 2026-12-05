# M6 — Comparative evaluation and optimization

Status: M6.1 offline protocol verified (352/352 on PR CI), PR #26 merged; M6.2 verified offline; screen NO-GO; evidence submitted for review; [offline disposition](../design/m6-offline-disposition.md) permits only M6.1 and reviewed M6.2. Real work depends on original M4–M5 live gates.

## Work packages

- M6.1 — [Frozen offline protocol v1](../design/m6-benchmark-protocol.md), 288 matched synthetic cases, five arms and preregistered endpoint verified; [evidence](../../evidence/m6/protocol.md). Real workload/rubric and sample-size registration remains required before M6.3.
- M6.2 — [Deterministic comparison and fault-suite execution](../design/m6-replay-execution.md) verified (356/356 twice; 1,440 evaluations each); [results](../../evidence/m6/comparison.md) record NO-GO on elapsed. M6.3 onward gated.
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
