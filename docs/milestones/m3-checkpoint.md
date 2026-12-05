# M3 — Graceful checkpoint and safe pause

Status: M3.1–M3.2 offline implemented and tested; M3.3 next after review. PR #17 merged. Depends on M1 and accepted [M2 offline disposition](../design/m2-offline-disposition.md) for synthetic work; actual adapter operations remain gated by M2 live validation and E-M0-02. No live execution or scheduler authorization.

## Work packages

- M3.1 — Implemented and locally tested: typed task/generation/revision/attempt/owner-fenced boundary events, bounded operation inventory, settlement, explicit quiescence, exclusive deadline, forced/uncertain blocking and synthetic checkpoint/blocked persistence. 183/183 tests. No real process control or durable drain evidence. See [contract](../design/drain-contract.md) and [evidence](../../evidence/m3/drain.md).
- M3.2 — Offline shared-workspace capture implemented and locally tested: actual disposable Git index/worktree hashes and exact changed-file allowlist, immutable source snapshot, replayable synthetic drain receipts, native history/progress/criteria references, atomic checkpoint/journal/WAITING/wake persistence and explicit manifest verification. 194/194 tests. No independent byte restoration, live authenticated receipts or mandatory resume/transfer verification. See [contract](../design/capture-contract.md) and [evidence](../../evidence/m3/capture.md).
- M3.3 — Implement bounded semantic handoff protocol only when necessary; avoid full transcript copying and repeated summarization. Measure actual cost.
- M3.4 — Implement recovery reconciliation for incomplete tools, dirty workspace, ambiguous non-idempotent actions and missing host state.
- M3.5 — Exercise verified safe-pause adapter path on controlled workload and fault-injection harness.

## Verification and gate

- [ ] M3.2 verifies scoped capture metadata, changed artifact hashes, original criteria and journal integrity in disposable shared workspaces; full artifact restoration/transfer, real evidence and secret-handling gates remain open.
- [ ] Synthetic safe-boundary and unsupported/uncertain effect blocking verified in M3.1; actual adapter evidence and durable reconciliation remain open.
- [ ] Crash before/after checkpoint, quota surprise and corrupt state recover safely or block visibly.
- [ ] No unauthorized commit, rollback, mutation replay or credential persistence.
- [ ] Report checkpoint cost and forced-stop cases; no claim that all in-flight model reasoning can be restored.

Contracts: [recovery](../design/recovery.md), [usage policy](../design/usage-policy.md), [security](../design/security.md).
