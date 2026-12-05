# M0 read-only Codex protocol spike

Status: **mock transport verified; live host blocked** (2026-12-05).

The spike launches a dedicated Codex app-server process, performs the initialize handshake and calls only account/rateLimits/read. It never starts a turn, reads credentials directly, issues a reset, or creates a scheduled job. It does not attach to an existing user session. Official reference: https://github.com/openai/codex/blob/main/codex-rs/app-server/README.md . A successful read still does not establish quota coverage, safe pause, reset freshness or resume eligibility.

## Reproduction

From repository root, Node.js 20+:

    node experiments/m0/quota-observation.test.mjs
    node --test experiments/m0/codex-read.test.mjs

Only on a suitable signed-in host, with explicit authorization for the quota read:

    codex --version
    node experiments/m0/codex-read-cli.mjs --read-quota

The live command uses existing CLI configuration; no account switching or login is performed by the probe itself. Do not store raw provider payloads. Keep the sanitized report local; redact account information and usage if sharing.

## Evidence

Node v22.16.0, Linux local execution. Original PR #1 sources were checked against GitHub blob SHA and executed: 14 assertions passed; normal and malformed stdin fixtures handled. The new protocol test used a separate fake child process: 10/10 tests passed, covering handshake, privacy, empty payload, timeout, server exit, malformed/oversized messages, unexpected server request, ID mismatch, RPC error and missing binary. The CLI refuses invocation without the explicit flag and fails cleanly if Codex is absent. No live model turn or provider quota consumed.

## Limitations

Actual Codex, Claude and Gemini binaries unavailable in execution environment; GitHub direct network unavailable. Real account/reset read not verified. No cooperative stop, session resume, native coexistence or production scheduler implemented. The probe is disposable and does not fix final runtime language. It terminates its own child process, not a user session; stronger shutdown supervision belongs to a future production adapter. M0 remains open, with E-M0-02 live verification and final stack selection pending. Do not mark M1 started.
