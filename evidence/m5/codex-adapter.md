# M5.2 — Codex offline reference adapter evidence

Status (2026-12-05): offline verification passed at tested commit `60974665806a352151eaddc98e27070c037a2e1c`; PR #20 remains open. M5.1 previous 298/298; ten new cases. First CI at 047395e4d9bf0e667179fc86474c3139a4b7be91 failed to import the new test file because of a quote typo; corrected in tested commit. No production code changed in that correction.

Reproduce:

    python -m unittest discover -s tests -p test_codex_adapter.py -v
    python -m unittest discover -s tests -v

| Runner | Full suite | Elapsed suite |
| --- | ---: | ---: |
| [PR run 47510311731](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47510311731) | 308/308 | 11.268 s |
| [Push run 47510308355](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47510308355) | 308/308 | 14.148 s |

Both actual GitHub-hosted Ubuntu logs show Python 3.14.4, Git 2.56.1, all ten new cases individually ok and full suite OK, no skipped tests reported. Existing checkout action Node.js 20 deprecation warning remains; no test failure on corrected commit. No local rerun.

Fixtures cover exact thread metadata and resume plans without overrides, continuation/binding fence, exact returned thread and status, settings subset changes, synthetic authority and receipt digest, optional Goal guard, malformed/oversized JSON, diagnostic quota non-promotion, explicit interrupt plan and shared discovery conformance. Public sources and deliberately restricted response subset are in [contract](../../docs/design/codex-adapter-contract.md). Some generated schema pages could not be fetched. The fixture settings subset and caller assertions are not complete effective-settings or host authority evidence. No installed Codex, transport, real account or model calls; no actual safe stop, active Goal bridge, or actual resume. All original live gates remain open; M5.3 offline preparation next after review.
