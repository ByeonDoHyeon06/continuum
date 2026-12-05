# M0 quota observation spike

This is disposable feasibility code, not Continuum's runtime or a verified provider integration. It consumes synthetic/sanitized JSON from stdin and outputs only allowlisted numeric quota fields and fixed diagnostic identifiers. No network, model calls, credential access, hooks, or scheduling. It intentionally never determines resume eligibility, and coverage is always unverified. Extra/unknown limit fields must not be ignored by a future real policy.

Requirements: Node.js 20+ (experiment only; no final language selection).

```sh
node experiments/m0/quota-observation.test.mjs
printf '%s\n' '{"result":{"rateLimits":{"primary":{"usedPercent":92,"windowDurationMins":300,"resetsAt":1800000000}}}}' | node experiments/m0/inspect-fixture.mjs codex
printf '%s\n' '{"rate_limits":{"five_hour":{"used_percentage":88,"resets_at":1800000000}}}' | node experiments/m0/inspect-fixture.mjs claude
```

Only use synthetic fixtures or sanitized payloads. Never redirect raw host payloads into repository files. No session IDs, credentials, prompt contents or paths belong in published evidence. See [M0 feasibility protocol](../../docs/research/m0-feasibility.md) for real-provider tests that remain pending.
