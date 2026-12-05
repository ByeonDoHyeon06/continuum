# Development roadmap

**Current phase:** M2 — quota observation and predictive reserve (offline only).  
**Implementation status:** M1 merged via PR #13; M2.1–M2.6c research merged via PR #16; M2.7a–b provisional baseline, shadow and synthetic learning journal plus M2.7c read-only diagnostic preparation tested (167/167); live Codex read blocked. Live adoption and M2 exit remain blocked.  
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
| M2 | Quota & predictive reserve | M1 | M2.7 baseline/shadow integration preparation; live gate open | Non-inference monitoring, uncertainty-aware decisions and trace replay |
| M3 | Safe pause & checkpoint | M1, M2 | Planned | Coherent provider-neutral checkpoint, safe boundaries and failure recovery tests |
| M4 | Reliable same-session resume | M3 | Planned | Persistent scheduling, quota recheck, task identity and duplicate prevention |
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

M0 offline disposition accepted via PR #3; M1 offline gate merged via PR #13. M2.1–M2.5 offline tests passed (106/106); [calibration evidence](../evidence/m2/calibration.md) records 72 configurations, 8,640 training candidate runs and 240 held-out traces. Zero candidates pass the proposed practical training gate and the diagnostic fails holdout. Existing defaults remain experimental and unchanged. M2.6a dual-time quota runway/completion ETA implemented and tested (115/115); 960 synthetic archive records and 480 held-out cases, zero ETA overrides, unchanged defaults. See [ETA contract](design/eta-contract.md) and [evidence](../evidence/m2/eta-redesign.md). M2.6b phase-conditioned joint demand/time advisor tested (125/125); 17 overrides in 480 fresh synthetic cases, limited improvement with both gates false. See [context ETA contract](design/context-eta-contract.md) and [evidence](../evidence/m2/context-eta.md). M2.6c multi-cycle evaluation tested (134/134), 240 new tasks × seven policies; context ETA 1.44% faster than fixed 15% with unchanged forced stops/rework, below 5% screen and slower than ideal zero-loss reactive. See [multi-cycle evidence](../evidence/m2/multicycle.md). No adoption. Owner approved the baseline plus shadow direction after merging PR #16. M2.7a separates a provisional offline fixed baseline and read-only shadow diagnostics (144/144); see [shadow contract](design/shadow-contract.md) and [evidence](../evidence/m2/shadow.md). M2.7b [local learning journal](design/learning-contract.md) implemented and tested (157/157); explicit opt-in, scoped native-unit observations, censored forecast linkage, restart, revision fences, retention/deletion and duration export. M2.7c [read-only Codex diagnostic](design/codex-telemetry-contract.md) implemented and fake-child tested (167/167), actual executable unavailable. No live verified telemetry or executable snapshot. Next obtain explicitly authorized host evidence and review M2.7d disposition; no implicit M3 advancement. The M2 policy gate remains open. See [calibration disposition](design/calibration-contract.md). Do not advance to M3 or tag a release on the basis of this failed gate alone. The M2 live telemetry integration gate remains open; authenticated ingress, real process/workspace ownership, and scheduler remain gated. Live E-M0-02 remains mandatory before actual proactive execution; M4 cannot close and v0.2.0 cannot ship without a verified real end-to-end path. Same-session resume is the automatic default. Cross-provider transfer requires explicit task-specific user approval and fresh destination authority; real Codex → Codex first, then Codex → Claude Code, then Gemini. No real provider is supported yet. Offline experiments are not a verified runtime release.
