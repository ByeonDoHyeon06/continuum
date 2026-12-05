# M5.4 — Gemini CLI offline evidence

Date: 2026-12-05. Tested commit `e8ef31cbb6c63a2928bd6d684d468fc30e35c004`; PR #22 merged. Both job logs inspected; nine new tests (not eight as initially stated in PR) and 329 existing tests passed.

| Run | Suite | Elapsed |
| --- | ---: | ---: |
| [Push 47515655349](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47515655349) | 338/338 | 14.100 s |
| [PR 47515670768](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47515670768) | 338/338 | 15.479 s |

Reproduce: `python3 -m unittest discover -s tests -v`.

Fixture-only evidence: stable discovery, exact UUID candidate without overrides, alias/live binding rejection, continuation/settings/native retry fences, advisory hooks, malformed/foreign/bounded JSON rejection, quota fail-closed. No real installed CLI, host telemetry, hook overhead, safe interruption, launch or session resume verified. See [contract](../../docs/design/gemini-adapter-contract.md).
