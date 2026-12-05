# M4 — Durable scheduling and reliable same-session resume

Status: planned. Depends on: M3.

## Work packages

- M4.1 — Select and implement scheduler backend contract and durable wake intent with atomic state transition/outbox reconciliation.
- M4.2 — Implement leases, fencing, exact-session resume and launch receipts; prevent duplicate or concurrent native/managed resumes. Fence events and wakes by binding/ownership epoch as well as task generation. No transfer fallback.
- M4.3 — Implement actual quota recheck, multi-window deferral, bounded backoff and retry/deadline controls. No model wake probes.
- M4.4 — Handle completion, explicit cancellation, changed permissions, user intervention, workspace drift, and restart/sleep/offline.
- M4.5 — Run end-to-end controlled trials: initial request → proactive pause → wait → resume → verified completion. Demonstrate multiple quota cycles for one request, targeting Codex → Codex first on a verified host.

## Verification and gate

- [ ] Durable wake survives process restart; lost scheduler registration is detected and reconciled.
- [ ] Duplicate/out-of-order wakes and cancellation races produce no second launch or out-of-scope activity.
- [ ] Exact session and configuration are verified; no downgrade, provider switch or silent new session; source quiescence evidence required before later transfer.
- [ ] Actual quota checked before launch; unavailable approvals/identity block.
- [ ] At least one environment demonstrates complete controlled end-to-end flow with versioned evidence.
- [ ] Explicitly document whether host needs to remain running; do not claim unattended recovery while an unsupported host is off.

Contract: [recovery](../design/recovery.md).
