# M3.4 — Conservative restart reconciliation

Status: offline synthetic implementation and local tests. No real host discovery, process management, scheduling, model calls or execution authority.

## Recovery contract

OfflineTaskStore.reconcile requires the exact current Task snapshot. Within the existing SQLite write transaction, reload the snapshot, validate the checkpoint and source lineage, reject non-fake bindings or transfer destinations, and compare the caller's snapshot with durable state. A supplied HostObservation must be typed and bind the exact current task digest and current injected timestamp. It separately identifies the expected binding and native-history-reference digest, host state (idle, active, missing, unknown), asserted complete operation inventory and settled effects, receipt digest and optionally an existing launch digest. These are synthetic assertions, not independently authenticated host receipts. Time is caller injected; timestamp equality is not proof of live freshness.

- Terminal, registered and already blocked tasks are not automatically started or revived.
- Expired authorization blocks. An interrupted RUNNING, DRAINING or TRANSFERRING snapshot is conservatively blocked because this slice cannot prove the result of incomplete/non-idempotent operations or the current external owner. No automatic rollback, mutation replay, process kill or transfer retry.
- WAITING requires the durable M3.2 evidence, unchanged request, exact binding/history/ownership and original attempt lineage, complete settled operation inventory, confirmed idle host and explicit permission to inspect the workspace. Reinspect actual shared Git manifest with M3.2 verification; any recognized failure blocks. Caller must ensure quiescence from inspection through commit; the DB transaction is not a host/filesystem lock. The root is not persisted in the recovery journal.
- If all checks pass but wake time or injected quota eligibility is not ready, leave WAITING, its revision and wake intent unchanged. Otherwise atomically consume the wake and record WAKE to RESUMING. This is a persisted synthetic candidate, not a host invocation.
- RESUMING means a launch might have occurred. Never issue a second wake or automatically retry this attempt. Only a fresh ACTIVE report bound to the exact incremented attempt, original binding/history, complete settled effects and existing launch digest, with successful explicit workspace verification, can record LAUNCHED and transition to RUNNING. An idle/missing/unknown host, absent launch receipt, changed workspace or unresolved effects blocks. A real host may have legitimately changed the workspace after launch; that still blocks under this intentionally conservative model. Reconciliation of a definitive no-launch/quota-denial receipt and durable retry authority remains M4.
- Missing observation blocks where required. A stale/foreign observation or stale caller snapshot is rejected without mutation. Corrupt or unreadable durable evidence causes an explicit error rather than fabricating a new state; it does not automatically retire a wake in a corrupt database.

A transition records the reason and supplied typed host observation in the existing journal transaction with task revision and wake retirement. A block preserves the checkpoint for review and retires the current wake. No automatic exit from BLOCKED; no guarantee that marking BLOCKED stops an existing host. Exception rollback preserves pre-transition state. Journal recovery payload is protected by the existing row digest/head validation, not a separately authenticated receipt or replay-proof audit system.

## Enforcement and limitations

For a current M3.2 evidence-bearing checkpoint, the ordinary store.apply WAKE, LAUNCHED and QUOTA_DENIED paths reject instead of bypassing reconciliation. Direct prepare/bind of an evidence-bearing checkpoint is also deferred until verified transfer integration. Existing legacy synthetic fixtures and pure preview/reducer APIs remain available; the new recovery method rejects legacy checkpoints as insufficient recovery evidence. This is not universal enforcement across arbitrary legacy fixture calls or raw database writes.

No trusted host receipt verification, atomic workspace lease, controller crash/process kill test, reliable negative-launch evidence, real scheduler integration, quota observation verification, production recheck capability or output quality validation. M3.5 offline fault-injection and subsequent M4 reconciliation/launch coordination remain separate. Original M2/E-M0-02 live gates and M5 explicit authorization remain mandatory.

See [evidence](../../evidence/m3/reconciliation.md), [capture](capture-contract.md), [handoff](handoff-contract.md) and [recovery](recovery.md).
