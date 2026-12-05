# M1.5 — Operator and M1 offline gate verification

Date: 2026-12-05. Local Linux/Python 3.13.5; standard library and SQLite. No model calls or provider requests were made by the tests.

Reproduce from repository root:

```sh
python -m unittest discover -s tests -q
python -m continuum demo
```

Result: 55/55 tests passed (45 previous regression + 10 new operator tests), 5.792 seconds for the local test run. Test-suite duration is not a runtime benchmark.

| Coverage | Outcome |
| --- | --- |
| Consistent status/history and metadata-only output | Passed |
| Explicit cancel confirmation, exact revision and time validation | Passed |
| Second connection, intervening resume and stale cancel rejection | Passed |
| Pending transfer cancellation and durable aborted intent | Passed |
| TRANSFERRING x 13 actions added to prior 9-state x 13-action matrix | Passed |
| Non-fake active binding rejected | Passed |
| CLI status/history/cancel via subprocess | Passed |
| Missing/empty database not created/initialized | Passed |
| CLI demo completes both paths without a pending wake | Passed |
| Corrupted journal rejected for history and cancel | Passed |

## M1 exit review (offline only)

- All ten lifecycle states and thirteen ordinary actions are covered by matrix tests; transfer-specific prepare/bind tests are separate. This is finite example coverage, not a formal proof of all executions.
- Repeated fake same-session resume, exact original scope, generation fences, terminal behavior and old-owner rejection are verified by existing regression and integration tests.
- Explicit fake transfer preserves the original request and checks destination authority; old execution binding cannot resume or complete. Cancellation invalidates pending wake/transfer intent.
- Turn-ended does not imply complete; all criteria required.
- Core lifecycle decisions and observer-free simulation do not call models or providers; request/binding authority constraints tested.
- Explicit opt-in, capability-based manual fallback and durable restart were tested through the fake controller. SKILL.md instructions are documented, not evaluated for actual host skill discovery or agent compliance. The operator is local-only.

M1 offline implementation gate is satisfied by these tests, pending PR review/merge. E-M0-02, M4/M5 real-provider verification and M6 benchmarks remain mandatory. No release tag is implied; v0.1.0 still requires M2.

## Local tested Git blob identities

| File | SHA-1 |
| --- | --- |
| continuum/store.py | fc077bb09c4ea7223294e6b59bff077b745d2559 |
| continuum/operator.py | 2ce6cc940b6fdb1a2b8ad92c2bb7b947d651a979 |
| continuum/__main__.py | 7a7ee4a318de2ea74abe78e077b474ca337c7137 |
| tests/test_operator.py | 99563fcad6005562e12af8415c6de8a02aa6a889 |

Limitations: no live scheduler, authentication, provider process fencing, host skill runtime, actual quota sampling, cross-platform CI or external workspace transfer. No full historical replay or hostile database-owner protection. The operator scans local lineage/history, which is acceptable for M1 but needs performance profiling in M6.
