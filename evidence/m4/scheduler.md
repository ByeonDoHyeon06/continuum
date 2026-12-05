# M4.1 — Durable pull scheduler evidence

Status (2026-12-05): offline verification passed, tested commit `d68c8e3fad09c8a1628474131977448c5318b069`, PR #19 review pending. PR #18 merged at 15df00966df364ad058366993a3fd6fdb028b66a. No real provider or scheduler service.

Reproduce on POSIX with Git and Python >=3.11:

    python -m unittest discover -s tests -p test_scheduler.py -v
    python -m unittest discover -s tests -v

Ten new cases passed: restart reconstruction, missing/stale/duplicate registration projection, cancellation, deferral and old callback rejection, expiry/clock/budget, exact ticket fencing and read-only validation, legacy checkpoint exclusion, missing/corrupt wake fail-closed, projection update isolation on scan failure and bounded input validation.

| Runner | Full suite | Elapsed suite |
| --- | ---: | ---: |
| [PR run 47502012816](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47502012816) | 241/241 | 9.052 s |
| [Push run 47502007848](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47502007848) | 241/241 | 8.842 s |

Both actual CI logs show Python 3.14.4, Git 2.56.1, ten individual scheduler tests ok, suite OK, no skipped tests reported. Checkout emitted the existing Node.js 20 deprecation warning; no failure. These are suite durations, not scheduler overhead measurements. No local rerun. The previous SQLite schema and capture/reconciliation paths are unchanged. A disposable Git fixture captures real changed-file metadata; provider evidence is synthetic.

Scope: read-only bounded pull scheduler and disposable projection, not OS registration, a resident worker, exclusive lease, host launch, verified quota readiness or timing guarantee. Repeated validation may return the same candidate; M4.2 must prevent concurrent launch. Full-inventory scan cost at scale, real host power/sleep and external registration behavior remain unverified. No actual account/model calls. M2/M3/E-M0-02 and live M4 release gates remain open.
