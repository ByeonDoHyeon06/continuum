# M4.5 — Composed offline multi-cycle evidence

Status (2026-12-05): verified offline at tested commit `d1a4e380052c2d2c216e8419402a3d973aeae150`; PR #19 review pending. M4.4 previous 281/281; M4.5 adds four composed cases.

Reproduce on POSIX with Git and Python >=3.11:

    python -m unittest discover -s tests -p test_end_to_end.py -v
    python -m unittest discover -s tests -v

| Runner | Full suite | Elapsed suite |
| --- | ---: | ---: |
| [PR run 47507201267](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47507201267) | 285/285 | 16.026 s |
| [Push run 47507196707](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47507196707) | 285/285 | 14.815 s |

Both actual GitHub-hosted Ubuntu logs report Python 3.14.4, Git 2.56.1, all four new cases individually ok and full suite OK, no skipped tests reported. Existing checkout action Node.js 20 deprecation warning remains; no test failure. No local rerun.

Both runs report:

    M4.5 fixture: cycles=3 probes=6 deferrals=4 candidates=3 rows=12 attempts=4 elapsed_injected_s=179 exact_bytes=true

Positive case: one original request, one exact fake binding, three proactive DRAIN decisions and cooperative captures, multi-window reset deferral, sleep during a claimed probe, probe timeout after reopen, three fresh native candidates and command-bound synthetic launch confirmations. Four work chunks produce twelve actual disposable Git ledger rows. Final bytes and parsed rows match independent deterministic reference; incomplete criterion completion rejected, exact original criteria complete, terminal no-op and no active wake/lease/check. Immutable task, original binding/epoch and actual fixture bytes checked throughout. Negative cases block later-cycle workspace drift and ambiguous issued launch, and cancel a later pending probe with stale callback rejection.

Injected seconds are scenario time, not real latency or throughput. Byte equality is deterministic fixture correctness, not actual AI output quality or statistical non-inferiority. No actual provider read, model inference, host dispatch, OS registration or automatic background controller. Identical policy is supplied by the test caller; no new durable cross-checkpoint policy guarantee. No production module change. Live E-M0-02/M2/M3 and verified Codex-to-Codex E2E remain blocked, no v0.2.0 or M5 authorization. M4 offline evidence complete pending review and PR merge.
