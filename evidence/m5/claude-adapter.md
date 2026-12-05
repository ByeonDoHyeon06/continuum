# M5.3 — Claude offline reference adapter evidence

Status (2026-12-05): implementation and twelve test cases prepared; actual CI pending. M5.2 previous 308/308 and final CI passed. PR #20 extends 07754ec4eee2a976d35ecd01384991462c06e80a.

Reproduce:

    python -m unittest discover -s tests -p test_claude_adapter.py -v
    python -m unittest discover -s tests -v

Cases cover exact session UUID argv without overrides, rejection of aliases/foreign continuation, settings and mode fences, native conflict, fractional quota diagnostic and redaction, missing/elapsed windows, malformed input, advisory session/tool hooks, Stop and StopFailure, foreign hooks and shared discovery. See [contract](../../docs/design/claude-adapter-contract.md) for public sources. No actual Claude installation, hook registration, process, account or model calls. Actual CI required before verification claim. M5.3a real transfer stays gated.
