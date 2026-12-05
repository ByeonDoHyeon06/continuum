# Architecture decisions

Status: D001–D009 baseline approved by the owner on 2026-12-05; open implementation choices remain subject to M0 evidence. Record changes with date, alternatives, rationale and evidence.

| ID | Accepted design decision | Rationale |
| --- | --- | --- |
| D001 | Provider-neutral core + capability adapters | No dependency on Codex Goals or any single host |
| D002 | Request-scoped opt-in and immutable scope | Resume only the authorized task, not a new roadmap item |
| D003 | Deterministic monitoring/control; model assistance only at semantic handoff when required | Preserve inference budget and quality |
| D004 | Adaptive reserve with measured uncertainty; native-first fallback | Minimize forced interruption and wasted capacity |
| D005 | Native session history + minimal supplementary checkpoint | Avoid full repeated summaries and preserve original context |
| D006 | Durable scheduler + generation/lease/idempotency | Handle restart and stale/duplicate wake safely |
| D007 | Quality and measured user-facing performance over arbitrary size limits | Complexity is justified by evidence, not line count |
| D008 | Verified support matrix with explicit degraded modes | No unsupported cross-platform promises |
| D009 | Local-first default; no autonomous cross-account/model changes | Respect privacy, permissions and provider limits |

## Provisional decisions from E-M0-03

See [M0 disposition](research/m0-disposition.md). Accepted for offline implementation via PR #3; subject to measured product performance:

| ID | Decision | Rationale |
| --- | --- | --- |
| D010 | Python >=3.11 resident Core; SQLite transactional local state | Local transaction checks pass; avoid high measured Python subprocess startup overhead with persistent process; revisit after profiling |
| D011 | Controller-owned reference adapter; fake scheduler first | Codex app-server candidate, no assumption of arbitrary UI session access; native scheduling deferred to M4 |
| D012 | Offline development separated from live provider gate | No installed CLI; live E-M0-02 required before actual operation and M4 exit; no provider support claim |

## Open decisions for M1 onward

- Runtime packaging, cross-platform compatibility, startup/idle CPU and memory; reevaluate D010 against measured product overhead.
- Host-controlled wrapper vs attach-to-existing-session integration; no assumption that an installed skill can control arbitrary desktop sessions.
- Per-provider quota telemetry and cooperative safe-pause mechanisms, especially hosted chat surfaces.
- Threshold calibration, observation cost, semantic handoff budget and handling unknown completion signals.
- Scheduler backends, offline/host-sleep behavior, persistence and coordination with native auto-continue.
- License and distribution channels; no license chosen by this baseline.
- Supported operating systems and initial adapter sequencing based on evidence, not hardcoded platform assumptions.
