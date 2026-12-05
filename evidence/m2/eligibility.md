# M2.3 — Offline eligibility and retry evidence

Date: 2026-12-05. Linux/Python 3.13.5, standard library. No live provider requests, scheduler or inference calls.

Reproduce from repository root:

    python -m unittest discover -s tests -v

Observed final result: 88/88 tests passed (73 prior regression + 15 new eligibility tests), 6.062 seconds in the local environment. Suite duration is not a product performance benchmark.

| New verification | Result |
| --- | --- |
| Multiple limiting reset hints, max of applicable resets, fresh read before READY | Pass |
| Nonlimiting window does not delay recheck | Pass |
| Initial ALLOW and cached or delayed measurement cannot bypass fresh read | Pass |
| Reset without recovery leads to later recheck | Pass |
| Unknown reset, partial coverage and bounded retry | Pass |
| Transient retry-after and finite attempt budget | Pass |
| Authentication, approval, unsupported and permanent errors block | Pass |
| Exclusive deadline for reset, retry and late result | Pass |
| Probe timeout, caller-driven expiry and stale-ticket rejection | Pass |
| Poll throttling and backward clock rejection | Pass |
| Foreign tickets and failure cannot be overridden by ALLOW | Pass |
| Live/unsupported capability cannot activate offline policy | Pass |
| Deterministic bounded jitter and timestamp overflow | Pass |
| Invalid retry configuration and cost inventory | Pass |

The reset/recovery sequence uses synthetic timestamps and costs. A test with both limits depleted and resets at 100/200 first claims at 200; if a fresh observation remains depleted with a new limiting reset at 250, it waits and only becomes READY on a new eligible observation at 250. This is not a real provider trace.

Tested source identities (Git blob SHA-1):

| Path | SHA-1 |
| --- | --- |
| continuum/usage.py | e8555cfdb2c6b18d53700e85085212ddba1db6a6 |
| continuum/eligibility.py | 539ad2223c9f31b1084c21bdab139eccb614f958 |
| tests/test_eligibility.py | ca2f112fe76da8df5823482f27da4d536ea517e1 |

The episode is in-memory and single-caller only. Time, failure classification and telemetry are synthetic. There is no durable retry state, provider response authentication, actual read or external scheduling. An advisory READY result must not be used as a standalone launch permission. M2.4 trace replay, M2.5 calibration and the live telemetry gate remain open. See [contract](../../docs/design/eligibility-contract.md).
