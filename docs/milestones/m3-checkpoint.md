# M3 — Graceful checkpoint and safe pause

Status: M3.1–M3.4 offline implemented and tested; M3.5 offline fault injection verified (231/231 on two CI runs); offline review accepted, PR #18 merged. Live M3 gate open. PR #17 merged. Depends on M1 and accepted [M2 offline disposition](../design/m2-offline-disposition.md) for synthetic work; actual adapter operations remain gated by M2 live validation and E-M0-02. No live execution or scheduler authorization.

The [isolated Execution Control trial](../design/execution-control-trial.md) can verify specific real M3 behaviors on a disposable thread with an approved injected signal. The existing real integrated M3 safety and M2 prerequisites continue to apply to proactive operation.

## Work packages

- M3.1 — Implemented and locally tested: typed task/generation/revision/attempt/owner-fenced boundary events, bounded operation inventory, settlement, explicit quiescence, exclusive deadline, forced/uncertain blocking and synthetic checkpoint/blocked persistence. 183/183 tests. No real process control or durable drain evidence. See [contract](../design/drain-contract.md) and [evidence](../../evidence/m3/drain.md).
- M3.2 — Offline shared-workspace capture implemented and locally tested: actual disposable Git index/worktree hashes and exact changed-file allowlist, immutable source snapshot, replayable synthetic drain receipts, native history/progress/criteria references, atomic checkpoint/journal/WAITING/wake persistence and explicit manifest verification. 194/194 tests. No independent byte restoration, live authenticated receipts or mandatory resume/transfer verification. See [contract](../design/capture-contract.md) and [evidence](../../evidence/m3/capture.md).
- M3.3 — Offline bounded handoff implemented and tested: fixed native continuation signal, exact original request/scope and ordered criterion preview for explicitly selected fake destination, bounded optional notes, source/intent/checkpoint and reviewed digest checks. 203/203 tests; measured synthetic byte/CPU costs, zero model calls. No prompt submission, authenticated approval, verified semantic quality or live cost. See [contract](../design/handoff-contract.md) and [evidence](../../evidence/m3/handoff.md).
- M3.4 — Offline restart reconciliation implemented and tested: exact synthetic host observation and attempt/owner binding, workspace reinspection, atomic wake consumption or blocking, confirm an already-launched attempt without retry, guard ordinary captured-checkpoint resume/transfer bypasses. 221/221 tests; live host state, authenticated receipt, definitive quota-denial retry and scheduling remain unverified. See [contract](../design/reconciliation-contract.md) and [evidence](../../evidence/m3/reconciliation.md).
- M3.5 — Offline process fault-injection harness verified: SIGKILL before/after capture, wake and launch-confirmation commits, two-process wake contention, cancellation, quota surprise and timing sample. Ten new cases and 231/231 full tests passed twice on GitHub-hosted Ubuntu. [Protocol](../design/fault-injection-contract.md) and [evidence](../../evidence/m3/fault-injection.md). Verified real safe-pause adapter trial remains open.

## Verification and gate

- [ ] M3.2 verifies scoped capture metadata, changed artifact hashes, original criteria and journal integrity in disposable shared workspaces; full artifact restoration/transfer, real evidence and secret-handling gates remain open.
- [ ] Synthetic safe-boundary and unsupported/uncertain effect blocking verified in M3.1; actual adapter evidence and durable reconciliation remain open.
- [x] Offline process SIGKILL before/after capture/wake/launch-confirmation commits, competing wake consumers, stale cancellation and synthetic quota surprise verified in M3.5 (two CI runs). Physical power-loss and real host outcomes remain unverified.
- [ ] No unauthorized commit, rollback, mutation replay or credential persistence.
- [ ] Report checkpoint cost and forced-stop cases; no claim that all in-flight model reasoning can be restored.

## Offline disposition

M3 offline engineering and fault-injection evidence is complete and PR #18 merged. M4.1 synthetic scheduling may proceed under D023; the original M3 live adapter exit, E-M0-02, M2 live policy/telemetry, actual host authority and quality remain open. No real scheduler activation or release.

Contracts: [recovery](../design/recovery.md), [usage policy](../design/usage-policy.md), [security](../design/security.md).
