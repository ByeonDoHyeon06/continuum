# Development roadmap

**Current phase:** M4 — durable scheduling and same-session resume (offline only).  
**Implementation status:** M1 merged via PR #13; M2.1–M2.6c research merged via PR #16; M2.7a–d offline baseline/shadow/learning/diagnostic and integration review tested (172/172); live Codex read blocked. Offline M2 disposition merged via PR #17; M3.1–M3.5 fenced drain, durable capture, bounded handoff, recovery and process fault injection verified offline (231/231 on two CI runs). PR #18 merged; M3 live gate remains open. M4.1 pull scheduler verified offline (241/241 on two CI runs); M4.2 lease verified offline (254/254 on two CI runs). Live adoption and original M2 exit remain blocked.  
**Planning date:** 2026-12-05.

## Operating model

- Progress by validated capability and exit gates, not calendar dates or number of commits.
- One reviewable risk or capability per change. Native platform integration is optional behind common contracts.
- Reliability, final output quality, task boundary correctness and low inference overhead outrank implementation size.
- Provider-specific uncertainty must be resolved through documented, authorized experiments before a compatibility claim.
- A failed gate triggers redesign or a scope reduction, not a silent relaxation of the product's guarantees.

## Milestones

| ID | Target | Depends on | Status | Exit summary |
| --- | --- | --- | --- | --- |
| M0 | Design & feasibility | — | Offline disposition accepted; live gate deferred | Baseline reviewed; evidence-backed integration decisions and experiment authorization |
| M1 | Request-scoped lifecycle | Accepted M0 offline disposition | Offline gate passed; merged | Task state machine, separated request/execution identity, portable checkpoint schema, ownership fencing and skill contract verified |
| M2 | Quota & predictive reserve | M1 | Offline review merged; live gate open | Non-inference monitoring, uncertainty-aware decisions and trace replay |
| M3 | Safe pause & checkpoint | M1, accepted M2 offline disposition for synthetic work; live gates for real work | Offline verification passed; PR #18 merged; live gate open | Coherent provider-neutral checkpoint, safe boundaries and failure recovery tests |
| M4 | Reliable same-session resume | Reviewed M3 offline disposition for synthetic work; M3/M2 live gates for real work | M4.1–M4.2 offline verified; M4.3 next after review | Persistent scheduling, quota recheck, task identity and duplicate prevention |
| M5 | Multi-provider integration & explicit task transfer | M1–M4 | Planned | Per-provider capabilities assessed; Codex → Claude Code same-host transfer verified before expanding directions |
| M6 | Comparative performance | M4, M5 | Planned | Reproducible evidence of value vs native reactive resume and quality non-inferiority |
| M7 | Stable release | M6 | Planned | Security, reliability, distribution, support matrix and documentation gates |

Milestone plans: [index](README.md#milestone-plans).

## Release policy (proposed)

| Version | Verified outcome |
| --- | --- |
| v0.0.1 | Reviewed documentation baseline (M0 design portion; not a runtime release) |
| v0.1.0 | Request lifecycle and reserve simulation (M1–M2) |
| v0.2.0 | End-to-end controlled pause/resume on at least one verified environment (M3–M4) |
| v0.3.0 | Multi-provider preview with per-capability status and verified same-host explicit transfer (M5; otherwise revise release scope transparently) |
| v0.9.0 | Comparative evidence and release candidate (M6) |
| v1.0.0 | Stable, supported, distribution-ready system (M7) |

Tags are not issued by this plan. Versions are proposed gates, not deadlines. Patches fix an existing verified capability; breaking contract changes require an explicit migration/version policy.

## Next authorized work

M0 offline disposition accepted via PR #3; M1 offline gate merged via PR #13. M2.1–M2.5 offline tests passed (106/106); [calibration evidence](../evidence/m2/calibration.md) records 72 configurations, 8,640 training candidate runs and 240 held-out traces. Zero candidates pass the proposed practical training gate and the diagnostic fails holdout. Existing defaults remain experimental and unchanged. M2.6a dual-time quota runway/completion ETA implemented and tested (115/115); 960 synthetic archive records and 480 held-out cases, zero ETA overrides, unchanged defaults. See [ETA contract](design/eta-contract.md) and [evidence](../evidence/m2/eta-redesign.md). M2.6b phase-conditioned joint demand/time advisor tested (125/125); 17 overrides in 480 fresh synthetic cases, limited improvement with both gates false. See [context ETA contract](design/context-eta-contract.md) and [evidence](../evidence/m2/context-eta.md). M2.6c multi-cycle evaluation tested (134/134), 240 new tasks × seven policies; context ETA 1.44% faster than fixed 15% with unchanged forced stops/rework, below 5% screen and slower than ideal zero-loss reactive. See [multi-cycle evidence](../evidence/m2/multicycle.md). No adoption. Owner approved the baseline plus shadow direction after merging PR #16. M2.7a separates a provisional offline fixed baseline and read-only shadow diagnostics (144/144); see [shadow contract](design/shadow-contract.md) and [evidence](../evidence/m2/shadow.md). M2.7b [local learning journal](design/learning-contract.md) implemented and tested (157/157); explicit opt-in, scoped native-unit observations, censored forecast linkage, restart, revision fences, retention/deletion and duration export. M2.7c [read-only Codex diagnostic](design/codex-telemetry-contract.md) implemented and fake-child tested (167/167), actual executable unavailable. No live verified telemetry or executable snapshot. M2.7d [offline integration disposition](design/m2-offline-disposition.md) records 172/172 tests, consistent explicit fixed recheck, synthetic lifecycle/learning composition, and the continued live blocker. PR #17 merged. M3.1 [drain contract](design/drain-contract.md) implemented and tested (183/183): fenced events, operation settlement, explicit quiescence, deadline and forced/uncertain blocking through the synthetic store. See [evidence](../evidence/m3/drain.md). M3.2 [durable capture](design/capture-contract.md) implemented and tested (194/194): actual disposable Git worktree/index hashes, exact allowlist, persisted boundary and source evidence, atomic checkpoint/wake transaction and explicit manifest verification. See [evidence](../evidence/m3/capture.md). M3.3 [bounded handoff](design/handoff-contract.md) implemented and tested (203/203): fixed native signal and exact request/scope transfer preview, optional bounded notes, reviewed digest and original criteria, no model calls or execution. See [evidence](../evidence/m3/handoff.md). M3.4 [restart reconciliation](design/reconciliation-contract.md) implemented and tested (221/221): exact synthetic host/source observation, explicit workspace recheck, atomic wake consumption and launch confirmation, ambiguity blocks, captured-checkpoint bypass guard. See [evidence](../evidence/m3/reconciliation.md). M3.5 [process fault-injection harness](design/fault-injection-contract.md) passed all ten new cases and 231/231 full tests on both PR and push GitHub-hosted Ubuntu runs. See [evidence](../evidence/m3/fault-injection.md). PR #18 merged; M3 offline engineering accepted. M4.1 [pull scheduler](design/scheduler-contract.md) implemented with authoritative transactional SQLite wake intents and disposable registration projection, verified on two GitHub-hosted Ubuntu runs (241/241 each); see [evidence](../evidence/m4/scheduler.md). No real timers or launch authority. M4.2 [lease contract](design/lease-contract.md) implemented and verified offline (254/254 on two CI runs); [evidence](../evidence/m4/lease.md): transactional exclusive pre-dispatch lease, exact native continuation candidate issued once, command-bound synthetic receipt and conservative ambiguity resolution. SQLite v2 adds lease table with v1 upgrade. No provider launch. M4.3 quota recheck and bounded retry next after review. Actual safe-pause adapter gate remains open. No live stop, artifact backup or verified host checkpoint claim. Preserve original M2 live exit, policy-adoption and E-M0-02 gates; actual host telemetry, resource evidence and quality remain unverified. No live proactive execution, release tag, provider support or actual user-history collection. M4 live exit and v0.2.0 require a verified real end-to-end path. Same-session resume preserves exact configuration and request; cross-provider transfer requires explicit task-specific approval and fresh destination authority. Real Codex → Codex first, then Codex → Claude Code, then Gemini. Offline experiments are not a verified runtime release.
