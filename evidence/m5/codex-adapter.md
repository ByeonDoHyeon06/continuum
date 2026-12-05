# M5.2 — Codex offline reference adapter evidence

Status (2026-12-05): implementation and ten test cases prepared; actual CI pending. M5.1 previous 298/298. PR #20 extends ab20595de7e756202b68b3123bea1341e2bd7bde.

Reproduce:

    python -m unittest discover -s tests -p test_codex_adapter.py -v
    python -m unittest discover -s tests -v

Fixtures cover exact thread metadata and resume plans without overrides, continuation/binding fence, exact returned thread and status, settings subset changes, synthetic authority and receipt digest, optional Goal guard, malformed/oversized JSON, diagnostic quota non-promotion, explicit interrupt plan and shared discovery conformance. Public sources and deliberately restricted response subset are in [contract](../../docs/design/codex-adapter-contract.md). No installed Codex, transport, real account or model calls; no actual safe stop, Goal bridge, full settings evidence or real resume. Actual CI output required before declaring offline verification passed. Original live gates remain open.
