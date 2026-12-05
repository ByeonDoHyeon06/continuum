# M4.3 — Durable synthetic quota recheck evidence

Status (2026-12-05): verified offline on commit `83cfb4aac10a5d878afafb2efdd3195d452d41d4`; PR #19 remains open. Previous M4.2 suite 254/254; M4.3 adds 13 tests. No real host or provider calls.

Reproduce on POSIX with Git and Python >=3.11:

    python -m unittest discover -s tests -p test_quota_recheck.py -v
    python -m unittest discover -s tests -v

| Runner | Full suite | Elapsed suite |
| --- | ---: | ---: |
| [PR run 47504527317](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47504527317) | 267/267 | 9.300 s |
| [Push run 47504524378](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47504524378) | 267/267 | 9.161 s |

Both GitHub-hosted Ubuntu job logs show Python 3.14.4, Git 2.56.1, all 13 new tests individually ok and full suite OK, no skipped tests reported. Existing checkout action Node.js deprecation warning remains; no test failure. No local rerun; suite times are not production benchmarks.

Verified cases: fresh all-window ALLOW and atomic native candidate with quota metadata; latest limiting reset and limiting-only reset hint; stale/partial snapshot; persisted retry budget across restart; abandoned probe timeout; retry-after and deadline; fatal failure despite ALLOW; asserted VERIFIED support blocked; foreign scope, policy change and ordinary API bypass rejected; atomic deferral rollback and cancellation; v2 migration preserves existing held lease; corrupt probe fails closed. Existing v1 migration test adjusted to exercise upgrade to v3.

The selected synthetic policy is immutable for the waiting checkpoint episode and uses the provisional fixed reserve. A probe count is durable before any supplied response. No actual provider observation or authenticated receipt, account-wide read throttling, real timer, resident process, dispatch or model call. The test demonstrates a single database with caller-driven injected time and trusted mocked evidence. A definitive quota denial after an external dispatch is not implemented; ambiguous issued attempts must not be retried. No live M2/M3/E-M0-02/M4 or release gate passed. M4.4 next after review.
