# M3 — Graceful checkpoint and safe pause

Status: planned. Depends on: M1–M2.

## Work packages

- M3.1 — Implement safe-boundary events, drain request and deadlines; distinguish cooperative stop from forced interruption.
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
