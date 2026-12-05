# M2.1–M2.2 — Offline quota and reserve evidence

Date: 2026-12-05. Local Linux/Python 3.13.5. Standard library only. No external provider or model calls.

Reproduce from repository root:

    python -m unittest discover -s tests -v

Observed: 73/73 passed (55 M1 regression + 8 usage + 10 reserve tests). Latest local test-suite run: 5.833 s; not a product performance benchmark.

| Area | Verified case |
| --- | --- |
| Units and schema | Exact percentage-point fraction and request units; malformed values, floats, invalid capacity and context-window units rejected |
| Observation freshness | Missing/stale/future snapshots, elapsed reset, cached timestamps and unsupported status do not imply eligibility |
| Coverage and order | Missing/extra windows, unknown remaining/precision, duplicates, stale/conflicting events and retained watermarks after eviction |
| Poll gate | Minimum interval enforced including after a failed/unused read claim; backward timestamps do not start another poll |
| Cold start | Independent percent/request reserve and next-operation thresholds |
| Adaptive estimate | Empirical upper rate reacts to a burst; increased measurement age expands reserve; precision widens margin |
| Training isolation | No learning across reset/correction or partial-coverage boundary |
| Unknown/WAIT | Missing/mismatched cost units, missing capacity in cold start, verified/live input rejected; exhausted complete sample waits |
| Finish exception | All applicable windows must fit a bounded finish estimate with an evidence reference |
| Determinism | Reordering cost inputs does not change outcome; invalid policy config rejected |

Example synthetic burst trace, with 10-second forecast and zero measurement error: short-window remaining values 90, 89, 88, 48 percentage points at ten-second intervals. Three empirical interval rates are 0.1, 0.1, 4 percentage points/s. Base cost 3, next operation 2. At final observation, margin=40, reserve=43 and available=48; decision ALLOW. One second later margin=44, reserve=47 and the threshold=49; decision DRAIN. This is a unit-test scenario, not a measured provider trace or forecast reliability claim.

Published Git blob identity:

| Path | SHA-1 |
| --- | --- |
| continuum/usage.py | 42976b5b85da9c61f08e63e4e2e8aa1c9fc8dd42 |
| continuum/reserve.py | dbcc302f390a01e02c99c45cd5e7f5f23d2955b0 |
| tests/test_usage.py | fd71ca5920d955edeed38ef340de66006dcfc22f |
| tests/test_reserve.py | c3461110728ad4e35e3238d4710da40b3cec7987 |

The current slice has no real observation, authenticated adapter, model call, actual host pause, scheduler or end-to-end replay. Exact rational arithmetic, bounded local history and pure decision logic are verified against synthetic inputs only. Actual handoff/operation cost estimation, timing calibration, retry/backoff, comparison against fixed/reactive baselines and resource profiling remain pending. Do not infer safe real-world operation or economic benefit from test success. E-M0-02/M2 real telemetry integration gate remains open.
