# M0 — Documentation and feasibility

Status: in progress. Depends on: none. Deliverable: accepted design baseline and evidence-backed implementation route.

## Scope and work packages

- M0.1 — Establish README, roadmap, shared contracts and milestone plans; review product intent, invariants and exclusions.
- M0.2 — Build a capability investigation matrix for Codex, Claude Code, Gemini CLI and hosted targets. Record exact provider/version/auth/OS. Compare native auto-continue, existing reactive tools and proactive alternatives without assuming feature absence.
- M0.3 — Plan/perform authorized minimal probes: read real quota/reset without inference, observe events from current session, request cooperative pause at a tool boundary, persist and resume exact session/configuration, cancel and prevent duplicate resume. Verify native continuation race and required permissions.
- M0.4 — Compare runtime/installation approaches by performance, operational durability, security and maintainability. Select implementation stack and storage/scheduler approach after evidence.
- M0.5 — Record benchmark protocol, baseline targets and known blockers; decide whether to proceed, adapt or stop.

## Exit gates

- [x] User-reviewed baseline and architecture decision log (approved 2026-12-05).
- [x] Documented vs verified capabilities distinguished, with evidence links and unsupported cases (see feasibility evidence; no live capability verified).
- [ ] At least one environment demonstrates a feasible end-to-end control path or a documented no-go/redesign.
- [ ] Runtime and first adapter approach chosen with rationale; experiments have explicit authorization and bounded costs.
- [ ] No unverified capability presented as implemented.

M0.1 is approved. M0.2 documentation investigation and M0.3 offline quota-observation spike are recorded in [feasibility evidence](../research/m0-feasibility.md). Live E-M0-02 and final stack selection remain pending; no product runtime, live sessions, quota consumption or scheduling has been executed. See [compatibility](../design/compatibility.md) and [evaluation](../design/evaluation.md).
