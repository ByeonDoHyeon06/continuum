# M4 — Durable scheduling and reliable same-session resume

Status: PR #18 merged; M4.1 offline verified (241/241 on two CI runs); M4.2 offline lease verified (254/254 on two CI runs); M4.3 offline quota recheck verified (267/267 on two CI runs); M4.4 offline host lifecycle verified (281/281 on two CI runs); M4.5 composed offline trials verified (285/285 on two CI runs); M4 offline evidence complete, PR #19 merged. Depends on reviewed M3 offline evidence for synthetic work; real M3 safe-pause/host evidence and M2/E-M0-02 gates for live operation. No actual scheduler or host launch authorized.

The [split live gates](../design/live-validation-gates.md) allow separately authorized exact-thread restart and resume experiments with an injected signal. Real quota decisions, scheduler activation and the integrated M4 live exit still require their original evidence.

## Work packages

- M4.1 — Implemented and verified offline (241/241 tests on two CI runs): pull-based SQLite outbox and advisory schedule, exact fenced wake tickets, bounded consistent scan, missing/stale/duplicate projection reconciliation and callback revalidation. No new schema, real scheduler registration or execution authority. See [contract](../design/scheduler-contract.md) and [evidence](../../evidence/m4/scheduler.md).
- M4.2 — Implemented and verified offline (254/254 tests on two CI runs): durable exclusive pre-dispatch lease, one-shot exact-session launch candidate, command-bound synthetic receipt, expiry and ambiguity fencing, v1-to-v2 SQLite upgrade. No actual provider launch, native/managed arbitration or transfer fallback. See [contract](../design/lease-contract.md) and [evidence](../../evidence/m4/lease.md).
- M4.3 — Implemented and verified offline (267/267 tests on two CI runs): durable quota policy/probe and claimed attempt count; fixed-baseline fresh mocked recheck, latest limiting reset, bounded backoff, retry/deadline fences, atomic deferral or lease issuance. SQLite v3 upgrades v1/v2. Actual provider quota reads and verified host authorization remain gated. See [contract](../design/quota-recheck-contract.md) and [evidence](../../evidence/m4/quota-recheck.md).
- M4.4 — Implemented and verified offline (281/281 tests on two CI runs): explicit task-fenced synthetic host events, durable hold across offline/sleep/restart, invalidate interrupted probe while preserving budget, revalidate authority/session/workspace on return, block intervention or ambiguous issued launch, cancel and require original completion criteria. No OS listeners or real process management. See [contract](../design/host-lifecycle-contract.md) and [evidence](../../evidence/m4/host-lifecycle.md).
- M4.5 — Offline composed trials verified (285/285 tests on two CI runs): three quota-triggered cooperative pauses, durable capture, reset deferral, sleep/interrupted probe and timeout/reopen, fresh recheck, exact native candidate and synthetic launch confirmation, reference artifact and original criteria completion. Later-cycle drift, ambiguity and cancel negative trials. [Contract](../design/e2e-contract.md), [evidence](../../evidence/m4/e2e.md). Both CI runs observed three cycles, six probes, four deferrals, three unique candidates, four execution attempts, twelve correct rows, and byte-exact reference artifact. Verified real Codex-to-Codex trial remains mandatory.

## Verification and gate

- [x] Offline durable wake survives process restart; missing/stale/duplicate disposable registrations detected and reconciled. Real OS/backend registration and resident worker remain unverified.
- [ ] Offline M4.2 competing lease acquisition, one-shot issuance, stale/expired tickets and cancellation verified; real native/managed launch races remain unverified.
- [ ] Offline exact native continuation candidate and command-bound synthetic receipt preserve session/binding/configuration; actual host session and source quiescence evidence remain required.
- [ ] Offline M4.3 fresh mocked quota and fixed policy are checked before issuing a candidate; failure, missing/invalid telemetry, bounded retry and expiry are handled. Actual provider quota, approval and identity evidence before real launch remain required.
- [ ] Offline multi-cycle E2E verified against deterministic reference with later-cycle failure tests. A verified real environment demonstrating controlled end-to-end flow is still required.
- [ ] Offline M4.4 explicit host holds, restart, intervention and completion fences verified; local controller cannot act on a powered-off machine. Actual host power/sleep listeners and resident execution requirements remain unverified.

## Offline disposition accepted

M4 offline engineering evidence is complete; PR #19 merged. Original live M4 exit, v0.2.0, E-M0-02, M2 telemetry/policy and M3 safe-pause requirements remain open. M5 offline preparation separately authorized under [M5 offline disposition](../design/m5-offline-disposition.md); original real-provider gates remain. No release tag or actual scheduler activation.

Contract: [recovery](../design/recovery.md).
