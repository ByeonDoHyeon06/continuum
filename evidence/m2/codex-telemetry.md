# M2.7c — Read-only telemetry preparation

Date: 2026-12-05. Linux/Python 3.13.5, Node 22.16.0 available. PR #17 open at 25a04001b1f14ed6285c904972ae7f74e4e64a56; this slice extends the branch without merging.

Reproduce:

    python -m unittest discover -s tests -p test_codex_telemetry.py -v
    python -m unittest discover -s tests -q
    python -m continuum.codex_telemetry --read-quota

Observed: 157 prior regression tests passed (6.421 s); 10 new tests passed (4.516 s); final 167/167 passed (10.709 s). Durations are local suite times, not operational latency. The explicitly invoked preflight returned exit 3 and {"status":"blocked","reason":"codex-not-installed"}. command -v codex found no executable. No live child, account read, credentials, actual user data, model inference or scheduler was involved. Fake subprocess tests exercise the actual new Python transport.

| Verification | Result |
| --- | --- |
| Multi-bucket normalization, exact legacy alias deduplication | Pass |
| Conflicting legacy view kept distinct, unresolved alias flagged | Pass |
| Legacy-only view and absent ordinary permission | Pass |
| Denial, spend controls, credit and reset-credit flags; redaction | Pass |
| Unknown/malformed fields, invalid percentage types, no raw keys | Pass |
| Missing/elapsed resets, empty result | Pass |
| Bounded map and invalid inputs | Pass |
| Fake child checks exact initialize/initialized/read messages; response redaction | Pass |
| Timeout, exit, size, malformed/duplicate JSON, server request, wrong ID, RPC error, missing binary | Pass |
| CLI explicit opt-in and missing executable | Pass |

Local tested Git blob identities:
- continuum/codex_telemetry.py: eb396ea7aad4bc437ee28a1a2429e230e5f31bb7
- tests/test_codex_telemetry.py: 1a6386bae4eb5992e163619fbb6b3c902e5bb9af

Official schema/source reviewed: https://github.com/openai/codex/blob/main/codex-rs/app-server-protocol/schema/json/v2/GetAccountRateLimitsResponse.json . The code is a diagnostic parser and read-only transport candidate, not a verified production adapter. The measurement time and precision remain null, account/model binding and coverage unverified; no executable UsageSnapshot or resume permission is emitted. Actual installed-version compatibility, real quota/reset semantics, authenticated binding, actual host resource costs and all live gates remain unverified. M2.7c is partially implemented, not passed. See [contract](../../docs/design/codex-telemetry-contract.md).
