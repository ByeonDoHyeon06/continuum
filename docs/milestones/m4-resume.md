# M4 — Durable scheduling and reliable same-session resume

Status: PR #18 merged; M4.1 offline verified (241/241 on two CI runs); M4.2 offline lease implementation prepared, CI pending. Depends on reviewed M3 offline evidence for synthetic work; real M3 safe-pause/host evidence and M2/E-M0-02 gates for live operation. No actual scheduler or host launch authorized.

## Work packages

- M4.1 — Implemented and verified offline (241/241 tests on two CI runs): pull-based SQLite outbox and advisory schedule, exact fenced wake tickets, bounded consistent scan, missing/stale/duplicate projection reconciliation and callback revalidation. No new schema, real scheduler registration or execution authority. See [contract](../design/scheduler-contract.md) and [evidence](../../evidence/m4/scheduler.md).
- M4.2 — Offline implementation pending CI: durable exclusive pre-dispatch lease, one-shot exact-session launch candidate, command-bound synthetic receipt, expiry and ambiguity fencing, v1-to-v2 SQLite upgrade. No actual provider launch, native/managed arbitration or transfer fallback. See [contract](../design/lease-contract.md) and [evidence](../../evidence/m4/lease.md).
- M4.3 — Implement actual quota recheck, multi-window deferral, bounded backoff and retry/deadline controls. No model wake probes.
- M4.4 — Handle completion, explicit cancellation, changed permissions, user intervention, workspace drift, and restart/sleep/offline.
- M4.5 — Run end-to-end controlled trials: initial request → proactive pause → wait → resume → verified completion. Demonstrate multiple quota cycles for one request, targeting Codex → Codex first on a verified host.

## Verification and gate

- [x] Offline durable wake survives process restart; missing/stale/duplicate disposable registrations detected and reconciled. Real OS/backend registration and resident worker remain unverified.
- [ ] Duplicate/out-of-order wakes and cancellation races produce no second launch or out-of-scope activity.
- [ ] Exact session and configuration are verified; no downgrade, provider switch or silent new session; source quiescence evidence required before later transfer.
- [ ] Actual quota checked before launch; unavailable approvals/identity block.
- [ ] At least one environment demonstrates complete controlled end-to-end flow with versioned evidence.
- [ ] Explicitly document whether host needs to remain running; do not claim unattended recovery while an unsupported host is off.

Contract: [recovery](../design/recovery.md).
