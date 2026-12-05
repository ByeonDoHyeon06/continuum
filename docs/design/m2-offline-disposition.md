# M2.7d — Offline integration disposition

Date: 2026-12-05. Owner authorized review of the offline/live split after M2.7c. This disposition takes effect for subsequent offline implementation after review and merge of PR #17. It does not pass the original M2 live exit gate.

## Decision

The M2 offline engineering and research slice is complete. Continue with M3.1 (safe-boundary events and drain deadlines) using fake providers, injected time and synthetic artifacts only. This follows the earlier accepted M0 offline disposition (D012). M3/M4 offline work may proceed in milestone order; each new capability still requires its own review and evidence. Do not infer authorization to activate a real host or schedule jobs.

- Use the configurable fixed reserve as the provisional **offline integration** policy. Its 15% default is an experimental comparator, not a validated operating threshold. The adaptive/ETA research remains available for experiments and separate opt-in shadow diagnostics; no predictive superiority claim or live policy adoption.
- Keep stop and recheck policy consistent: EligibilityPlanner now accepts an explicit BaselineConfig. It uses that same fixed policy for initial hints and fresh-probe evaluation, without changing the historical adaptive default or replay results. Supplying a nondefault adaptive config together with a fixed config is rejected. There is no automatic mode switching. The integrating controller must carry the exact policy configuration; no durable policy binding is implemented here.
- A diagnostic result is not an executable UsageSnapshot, and neither an advisory ALLOW nor READY is execution authority. Simulations remain synthetic; actual host events, safe pause, artifact capture, account identity, permissions, completion evidence and recovery must be independently verified.
- The synthetic learning journal is opt-in and separate from task state. Forecasts censored by pause are not retroactively marked successful. The test harness explicitly calls both stores; it does not establish cross-store atomicity or a real collector.

## Gate separation

| Requirement | Offline disposition | Live disposition |
| --- | --- | --- |
| Bounded observation and exact-unit contracts | Implemented/tested with synthetic input | Coverage, freshness, precision, identity and reset semantics unverified |
| No model inference for observer/policy | Verified by offline code and fake transport scope | Real adapter behavior still unmeasured |
| Deterministic reserve and recheck | Tested; provisional fixed policy can be selected consistently | No production threshold or permission to operate |
| Request/configuration/criteria preservation | Demonstrated in synthetic integration harness | Actual model settings, host ownership and output quality unverified |
| Comparative evidence and overhead | Negative and limited-positive research retained; no further synthetic optimization required to start M3 offline | Predictor adoption, resource cost and comparative value not established |
| E-M0-02 / verified real quota integration | Read-only diagnostic and fake-child tests available | BLOCKED: Codex executable absent, no authenticated read |

No real provider support, live proactive pause/resume, user-history collection, scheduler activation or release is authorized. The original M2 live requirements remain open. M4 live exit and v0.2.0 require a verified real end-to-end path; v0.1.0 remains a proposed offline simulation release and is not tagged here. Cross-provider transfer still requires explicit task-specific approval and its own verified capability evidence. An offline test count is not a compatibility claim.

## Deferred verification and next work

On an explicitly authorized signed-in host, execute the one-shot [diagnostic procedure](codex-telemetry-contract.md); verify the installed protocol, source scope, measurement time/precision, complete applicable windows, reset/ordinary-use semantics and resource costs. Do not induce exhaustion, access credentials or silently infer live eligibility. If the provider cannot supply the needed evidence, explicitly downgrade to an independently verified native/reactive/manual capability or redesign the adapter; never weaken request scope or quality.

For M3.1, design a typed boundary/drain contract with deadlines, fenced task/attempt ownership, cooperative vs forced interruption, and unresolved-side-effect blocking. Continue using synthetic tests until the live gates are satisfied. M3.2+ artifact integrity, real checkpoint evidence and M4 durable scheduling remain separate work packages.

See [integration evidence](../../evidence/m2/integration-review.md), [M0 disposition](../research/m0-disposition.md), [M2 plan](../milestones/m2-reserve.md) and [M3 plan](../milestones/m3-checkpoint.md).
