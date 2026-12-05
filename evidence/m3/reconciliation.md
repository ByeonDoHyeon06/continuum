# M3.4 — Offline restart reconciliation evidence

Date: 2026-12-05. Local Linux/Python, disposable Git fixtures and SQLite. PR #18 open at e58dd6e149ac6341aa59d999a6134469e59ca890; extends it without merging. No actual provider, user repository mutation, inference, scheduler or host launch.

Reproduce:

    python -m unittest discover -s tests -p test_reconciliation.py -v
    python -m unittest discover -s tests -q

Observed: 203 prior tests passed (12.211 s); 18 new tests passed (1.862 s); final 221/221 passed (14.257 s). Suite times are not operational recovery latency measurements.

| New verification | Result |
| --- | --- |
| Close/reopen WAITING, consume wake, close/reopen RESUMING, reconcile existing launch without increasing attempt twice | Pass |
| Ambiguous launch blocks instead of retrying, blocked task remains unchanged | Pass |
| Missing host and changed workspace block, preserve capture and actual files | Pass |
| Unsettled effects block before workspace inspection | Pass |
| Wrong binding/history and stale observations handled conservatively | Pass |
| Quota unknown/unavailable or wake not due leaves durable wake unchanged | Pass |
| No explicit inspection authorization blocks before workspace access | Pass |
| Interrupted uncheckpointed drain blocks | Pass |
| Ordinary WAKE/LAUNCHED/QUOTA_DENIED and transfer cannot bypass captured checkpoint reconciliation | Pass |
| Expiry and legacy checkpoint recovery rejection | Pass |
| Already-active waiting session and active report without launch receipt block | Pass |
| Terminal task no-op | Pass |
| Injected journal exception rolls back wake consumption and revision; stale snapshot rejected | Pass |
| Corrupt capture fails closed with no new revision | Pass |

Local tested Git blob SHA-1:
- continuum/reconciliation.py: 7557892c0b2bb5ef5b952a71d6c9d00cfba0a798
- continuum/store.py: bed5ad5b7862ce6595beaa4fdef2b47ef6f3547f
- tests/test_reconciliation.py: cd28fa34edea6e5c9a50bfbee05662806ee770fb

The positive recovery fixture uses caller-asserted synthetic host reports, not actual process discovery or launch. Database close/reopen and injected transaction failure do not simulate real power loss or host process termination. Workspace verification is actual local Git inspection but depends on trusted workspace configuration and caller-held quiescence. Corrupt state is reported as an exception, not magically repaired. Captured-checkpoint quota denial/retry and transfer are deliberately blocked pending later integration; legacy mock paths remain distinguishable. No live gates passed. See [contract](../../docs/design/reconciliation-contract.md).
