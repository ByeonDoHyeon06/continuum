# M3.5 — Process fault injection

Status (2026-12-05): offline verification passed on two GitHub-hosted Ubuntu runs, tested commit `ea06e5535b352552858411013a1ade63b8381451`. PR #18 review and merge pending. Live adapter exit remains open.

Reproduce from a fresh checkout on POSIX with Git and Python >=3.11:

    python -m unittest discover -s tests -p test_fault_injection.py -v
    python -m unittest discover -s tests -v

Ten new cases passed, including six dedicated child-process SIGKILL tests (before/after commit for capture, wake, and launch confirmation), competing processes for one wake, stale cancellation, quota surprise and a small capture/reconciliation timing sample. Each kill requires its specific boundary marker and expected signal exit. Actual workspace HEAD/status/content and original task/binding are checked, not modified by recovery. See [protocol](../../docs/design/fault-injection-contract.md).

| Runner | Full suite | Elapsed suite | Capture sample | Recheck sample |
| --- | ---: | ---: | ---: | ---: |
| [PR run 47500052213](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47500052213) | 231/231 | 5.588 s | 41.323 ms | 41.138 ms |
| [Push run 47500051967](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47500051967) | 231/231 | 7.362 s | 44.368 ms | 108.089 ms |

Both job logs show Python 3.14.4, Git 2.56.1, all ten fault cases individually ok and full suite OK, no skipped tests reported. The timings are single fixture wall-time samples including Git/SQLite, not a latency distribution or live host overhead. Checkout emitted a Node.js 20 deprecation warning (runner uses Node.js 24), not a test failure; update the pinned action in a future CI maintenance change. Both PR and branch-triggered runs were observed, not scheduled Continuum jobs. The assistant runtime did not contain a full checkout and direct GitHub clone failed DNS resolution, so the verification uses actual CI logs rather than a local rerun.

The harness targets only disposable fixture processes and fake host reports. It cannot establish real provider safety, physical power-loss durability, trusted external operation outcomes or quality. No live gate or release is passed. The reviewed M3 offline path may proceed to M4.1 after PR merge. E-M0-02 and real M2/M3/M4 evidence remain mandatory.
