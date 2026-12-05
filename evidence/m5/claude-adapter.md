# M5.3 — Claude offline reference adapter evidence

Status (2026-12-05): offline verification passed at tested commit `341bfc843dfa0e0c39e97974711aa6bba57cb082`; PR #20 remains open. M5.2 previous 308/308 and final CI passed; M5.3 adds twelve tests.

Reproduce:

    python -m unittest discover -s tests -p test_claude_adapter.py -v
    python -m unittest discover -s tests -v

| Runner | Full suite | Elapsed suite |
| --- | ---: | ---: |
| [PR run 47511109214](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47511109214) | 320/320 | 14.549 s |
| [Push run 47511106310](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47511106310) | 320/320 | 16.481 s |

Both actual GitHub-hosted Ubuntu job logs show Python 3.14.4, Git 2.56.1, twelve individual new cases ok and full suite OK, no skipped tests reported. Existing checkout action Node.js 20 deprecation warning remains; no test failure. No local rerun.

Verified fixtures: exact canonical UUID interactive argv without overrides; reject alias, foreign continuation, setting and mode changes; native continuation conflict; fractional quota diagnostic and redaction; missing/elapsed window handling; malformed and bounded JSON; advisory session/tool hooks; Stop and StopFailure distinctions; foreign hooks; common discovery conformance. Public sources and restricted subset in [contract](../../docs/design/claude-adapter-contract.md).

Caller-supplied fixture identity, transcript-path digest and settings/ownership declarations are not authenticated. Stop and tool reports are not safe-boundary or completion receipts. Quota diagnostics never grant eligibility. No actual Claude installation, hook/status-line registration, process, account, model calls, timing measurement, real pause or resume, or native scheduler arbitration. No real support gate passed. M5.3a offline transfer conformance preparation next after review; real transfer and all prior live gates remain mandatory.
