# Development roadmap

**Current phase:** M2 — quota observation and predictive reserve (offline only).  
**Implementation status:** M1 merged via PR #13; M2.1–M2.2 usage contracts, bounded observation buffer and reserve candidate implemented and locally tested (73/73).  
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
| M2 | Quota & predictive reserve | M1 | In progress (offline only) | Non-inference monitoring, uncertainty-aware decisions and trace replay |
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

M0 offline disposition accepted via PR #3; M1 offline gate merged via PR #13. M2.1–M2.2 local usage observation and reserve candidate tests passed (73/73 total); see [quota contract](design/quota-contract.md) and [M2 evidence](../evidence/m2/quota-reserve.md). Next M2.3 UTC eligibility calculation, error classification and bounded backoff, then M2.4–M2.5 replay and calibration. The M2 live telemetry integration gate remains open; authenticated ingress, real process/workspace ownership, and scheduler remain gated. Live E-M0-02 remains mandatory before actual proactive execution; M4 cannot close and v0.2.0 cannot ship without a verified real end-to-end path. Same-session resume is the automatic default. Cross-provider transfer requires explicit task-specific user approval and fresh destination authority; real Codex → Codex first, then Codex → Claude Code, then Gemini. No real provider is supported yet. Offline experiments are not a verified runtime release.
