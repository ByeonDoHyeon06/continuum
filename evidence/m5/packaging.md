# M5.6 — Offline packaging evidence

Date: 2026-12-05. Tested commit `c6e71160cb8cbd9033b0027a310bcb750ae44916`; PR #24 merged. Both GitHub-hosted Ubuntu logs inspected; Python 3.14.4, Git 2.56.1.

| Run | Suite | Elapsed |
| --- | ---: | ---: |
| [Push 47516776632](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47516776632) | 345/345 | 9.677 s |
| [PR 47516791019](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47516791019) | 345/345 | 15.680 s |

Seven new tests passed: all three target diagnostics, invalid target/version, deterministic bundle and exclusion of unlisted files, no overwrite, missing/symlink inputs, foreign/extra member rejection, actual repository bundle. No installed agent, credentials, host registration, verified runtime version compatibility or live provider support. Reproduce: `python3 -m unittest discover -s tests -v`.
