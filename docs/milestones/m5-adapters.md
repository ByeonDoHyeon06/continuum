# M5 — Provider integration and explicit task transfer

Status: planned. Depends on: M1–M4. Provider investigations and first reference adapter can begin during preceding milestones after M0.

## Work packages

- M5.1 — Implement shared adapter conformance suite and capability negotiation (proactive, native, reactive, manual).
- M5.2 — Codex CLI/App Server adapter: verify observation, exact thread resume, safe controls and optional Goal bridge. No Goal requirement in core.
- M5.3 — Claude Code adapter: verify hooks/session identity, quota/reset data, pause boundary and native limit continuation coexistence.
- M5.3a — After verified Codex → Codex and Claude adapter prerequisites, implement explicit same-host Codex → Claude Code transfer with fresh authorization, portable checkpoint/artifact validation, source quiescence, durable transfer intent, ownership fencing and new destination session receipt. No automatic quota-driven transfer. See [task portability](../design/task-portability.md).
- M5.4 — Gemini CLI adapter: verify hook overhead, quota semantics and session-ID resume.
- M5.5 — Research ChatGPT, Claude and Gemini hosted surfaces and custom API-backed agents. Implement only supported integration paths; mark unknown/unsupported rather than simulate full support.
- M5.6 — Package platform entrypoints, version checks and setup/status diagnostics with least privilege; document install/uninstall and tested OS/auth combinations.

## Verification and gate

- [ ] Conformance suite shared by adapters; platform-specific behavior stays outside core.
- [ ] At least two independent providers verify request continuity with supported capabilities; all three initial CLI targets assessed with evidence.
- [ ] A proactive support claim requires actual telemetry + safe pause + durable resume; fallback modes labeled individually.
- [ ] Native continuation and managed scheduler cannot double-launch; old binding/epoch cannot launch or complete after transfer.
- [ ] Real Codex → Claude Code same-host transfer preserves task/criteria, verified dirty worktree state and fresh destination authorization; cancellation, crash, ambiguous launches, tampered artifacts and source concurrency fail safely. Report direction-specific evidence; other pairs and cross-host transfer are not implicitly supported.
- [ ] No UI/API access workaround or hidden model/account change.
- [ ] Versioned compatibility matrix and installation/operational requirements published.

Contract: [compatibility](../design/compatibility.md). Hosted interfaces are research targets, not mandatory full-proactive v1 support.
