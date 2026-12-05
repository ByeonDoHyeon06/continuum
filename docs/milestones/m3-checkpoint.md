# M3 — Graceful checkpoint and safe pause

Status: M3.1 offline next after review and merge of PR #17. Depends on M1 and accepted [M2 offline disposition](../design/m2-offline-disposition.md) for synthetic work; actual adapter operations remain gated by M2 live validation and E-M0-02. No live execution or scheduler authorization.

## Work packages

- M3.1 — Implement typed, task/attempt/owner-fenced safe-boundary events, drain requests and deadlines using injected time and fake provider evidence. Distinguish cooperative stop from forced interruption; unresolved side effects block. No real process control.
- M3.2 — Implement M1's versioned portable checkpoint schema and atomic capture/persistence; capture native history reference, exact task scope, workspace state, tool receipts, pending validation and execution configuration. Capture verified worktree/artifact manifest, staged/unstaged/untracked allowlisted state, test evidence and source ownership epoch.
- M3.3 — Implement bounded semantic handoff protocol only when necessary; avoid full transcript copying and repeated summarization. Measure actual cost.
- M3.4 — Implement recovery reconciliation for incomplete tools, dirty workspace, ambiguous non-idempotent actions and missing host state.
- M3.5 — Exercise verified safe-pause adapter path on controlled workload and fault-injection harness.

## Verification and gate

- [ ] Checkpoint can reconstruct the required task metadata without reinterpreting original request; portable checkpoint validates integrity, artifact fidelity, secret exclusion and original criteria in fake transfer tests.
- [ ] Safe boundaries demonstrated; unsupported active side effects block rather than replay blindly.
- [ ] Crash before/after checkpoint, quota surprise and corrupt state recover safely or block visibly.
- [ ] No unauthorized commit, rollback, mutation replay or credential persistence.
- [ ] Report checkpoint cost and forced-stop cases; no claim that all in-flight model reasoning can be restored.

Contracts: [recovery](../design/recovery.md), [usage policy](../design/usage-policy.md), [security](../design/security.md).
