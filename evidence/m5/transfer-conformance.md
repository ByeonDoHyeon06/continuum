# M5.3a — Offline transfer conformance evidence

Date: 2026-12-05. Tested code commit `36b1769fa89bbe7614fdfce9c11a9a24c23071bc` (PR #21 merged). Both GitHub Actions job logs inspected; all nine new cases and 320 existing cases passed.

| Run | Suite | Elapsed |
| --- | ---: | ---: |
| [Push 47512249010](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47512249010) | 329/329 | 9.454 s |
| [PR 47512265903](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47512265903) | 329/329 | 24.316 s |

Reproduce: `python3 -m unittest discover -s tests -v`.

Verified separately: disposable dirty Git workspace review and tamper rejection, captured-transfer guard preserved; fake Codex to fake Claude Code durable intent, epoch and wake fencing, explicit approval, unchanged scope and budget, destination mismatch/quota rejection, cancellation, ambiguous outcome blocking and restarted source rejection. No actual transfer, destination process/session creation, authenticated consent, source quiescence or real writer exclusion verified. See [contract](../../docs/design/m5-transfer-conformance.md). No runtime code changed in M5.3a. Live gates remain open.
