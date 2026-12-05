# M5 — Provider integration and explicit task transfer

Status: M4 offline evidence accepted (PR #19 merged); M5 offline preparation authorized under [disposition](../design/m5-offline-disposition.md). M5.1 offline discovery contract verified (298/298 on two CI runs); M5.2 offline fixture planner verified (308/308 on two CI runs); M5.3 offline fixtures verified (320/320 on two CI runs); M5.3a offline conformance verified (329/329 on two CI runs), PR #21 merged; M5.4 offline fixtures verified (338/338 on two CI runs), PR #22 merged; M5.5 research merged via PR #23; M5.6 offline packaging verified (345/345 on two CI runs), PR #24 merged; integration review verified (348/348 on two CI runs), PR #25 merged, real transfer gated. Original live M1–M4 gates remain mandatory for real integration.

## Work packages

- M5.1 — Offline typed discovery and capability evidence contract implemented and verified (298/298 on two CI runs): exact environment, full inventory, explicit mode assessment, strict wire and stable discovery conformance. No execution authority. See [contract](../design/adapter-contract.md) and [evidence](../../evidence/m5/adapter-contract.md).
- M5.2 — Codex App Server offline reference planner implemented and verified (308/308 on two CI runs): exact thread-ID metadata read/resume, bounded fixture response parsing, subset settings and synthetic authority/Goal guards, fixed continuation candidate, explicit interrupt candidate and diagnostic quota reuse. No Goal requirement in core, no live call or safe-stop verification. See [contract](../design/codex-adapter-contract.md) and [evidence](../../evidence/m5/codex-adapter.md).
- M5.3 — Claude Code offline fixture adapter implemented and verified (320/320 on two CI runs): bounded status-line quota diagnostics and hook signals, exact session UUID interactive resume candidate, settings subset and native continuation fences. No actual hooks, pause or native arbitration. See [contract](../design/claude-adapter-contract.md) and [evidence](../../evidence/m5/claude-adapter.md).
- M5.3a — Offline conformance verified (329/329 on two CI runs), see [contract](../design/m5-transfer-conformance.md) and [evidence](../../evidence/m5/transfer-conformance.md). Real scope unchanged: after verified Codex → Codex and Claude adapter prerequisites, implement explicit same-host Codex → Claude Code transfer with fresh authorization, portable checkpoint/artifact validation, source quiescence, durable transfer intent, ownership fencing and new destination session receipt. No automatic quota-driven transfer. See [task portability](../design/task-portability.md).
- M5.4 — Gemini CLI offline fixtures verified (338/338 on two CI runs): [contract](../design/gemini-adapter-contract.md), [evidence](../../evidence/m5/gemini-adapter.md). Real hook overhead, quota semantics and session-ID resume verification remain gated.
- M5.5 — Hosted and API-backed agent [documentation research](../design/hosted-api-research.md) merged via PR #23. Consumer hosted automation excluded; API primitives documented as future candidates, not verified support. No runtime implementation under offline disposition.
- M5.6 — [Offline packaging](../design/packaging-contract.md) verified (345/345 on two CI runs), [evidence](../../evidence/m5/packaging.md): explicit deterministic skill bundles, integrity and advisory version/setup diagnostics, manual installation/removal instructions. Actual CLI/OS/auth combinations remain unverified.

Integration review: [review and proposed disposition](../design/m5-integration-review.md). Original live gates remain open; subsequent narrow M6 scope recorded separately in [M6 disposition](../design/m6-offline-disposition.md).

## Verification and gate

- [ ] Conformance suite shared by adapters; platform-specific behavior stays outside core.
- [ ] At least two independent providers verify request continuity with supported capabilities; all three initial CLI targets assessed with evidence.
- [ ] A proactive support claim requires actual telemetry + safe pause + durable resume; fallback modes labeled individually.
- [ ] Native continuation and managed scheduler cannot double-launch; old binding/epoch cannot launch or complete after transfer.
- [ ] Real Codex → Claude Code same-host transfer preserves task/criteria, verified dirty worktree state and fresh destination authorization; cancellation, crash, ambiguous launches, tampered artifacts and source concurrency fail safely. Report direction-specific evidence; other pairs and cross-host transfer are not implicitly supported.
- [ ] No UI/API access workaround or hidden model/account change.
- [ ] Versioned compatibility matrix and installation/operational requirements published.

Contract: [compatibility](../design/compatibility.md). Hosted interfaces are research targets, not mandatory full-proactive v1 support.
