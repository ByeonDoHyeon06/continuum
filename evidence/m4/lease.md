# M4.2 — Offline lease verification

Status (2026-12-05): offline verification passed at tested commit `d059faf2e670b86fbe9fdccaa8c14d92b88881ee`. PR #19 remains open. No actual host execution.

Reproduce on POSIX with Git and Python >=3.11:

    python -m unittest discover -s tests -p test_lease.py -v
    python -m unittest discover -s tests -v

| Runner | Full suite | Elapsed suite |
| --- | ---: | ---: |
| [PR run 47503891564](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47503891564) | 254/254 | 10.335 s |
| [Push run 47503887285](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47503887285) | 254/254 | 10.505 s |

Both GitHub-hosted Ubuntu job logs show Python 3.14.4, Git 2.56.1, all 13 new lease tests individually ok, full suite OK, no skipped tests reported. Existing checkout Node.js deprecation warning remains; no test failure. No local rerun. Suite elapsed time is not a runtime benchmark.

New verification: reopen with exclusive claim, one-shot issuance and exact native candidate; pre-issue expiry and token replacement; issued ambiguity and no reissue; command-bound active receipt; unknown quota preserves wake; active-session synthetic observation and changed workspace block; deferral/cancel invalidate lease; concurrent independent SQLite connections yield one claim; injected issue failure rolls back lease/wake; v1-to-v2 upgrade preserves task, journal and wake; corrupt lease and invalid callbacks fail closed.

SQLite v2 adds a same-database lease table; prior v1 readers reject v2. Tests cover synthetic v1 migration fixture, not live deployments. Unique session digest prevents overlapping held/issued lease rows within this database; no cross-database, actual native or externally running process coordination tested. The one-shot candidate is not a host dispatch, nor is its receipt authenticated. Trusted synthetic ingress, injected clock/quota and caller-held workspace quiescence only. Cancellation retires local lease but cannot revoke an already externalized command or stop a real process. Real provider arbitration, launch receipt authentication, crash at external dispatch boundary, quota retry and host lifecycle remain open; no model/provider calls or OS registration. M4.3 next after review; original live gates remain.
