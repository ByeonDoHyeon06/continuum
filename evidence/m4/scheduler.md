# M4.1 — Durable pull scheduler evidence

Status: implementation prepared, CI verification pending (2026-12-05). PR #18 merged at 15df00966df364ad058366993a3fd6fdb028b66a; previous M3 suite 231/231. No new pass claim until CI output is available.

Reproduce on POSIX with Git and Python >=3.11:

    python -m unittest discover -s tests -p test_scheduler.py -v
    python -m unittest discover -s tests -v

Ten new cases cover restart reconstruction, missing/stale/duplicate registration projection, cancellation, deferral and old callback rejection, expiry/clock/budget, exact ticket fencing and read-only validation, legacy checkpoint exclusion, missing/corrupt wake fail-closed, projection update isolation on scan failure and bounded input validation. A disposable Git fixture captures real changed-file metadata; all provider evidence is synthetic. No OS service, timer, actual account or model calls. The previous SQLite schema and capture/reconciliation paths are unchanged.

Actual CI results, limitations and tested commit will be recorded after verification.
