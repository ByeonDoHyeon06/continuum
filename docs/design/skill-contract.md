# Skill and fake-provider contract (M1.4)

Status: implemented and locally tested offline. This is not a live provider integration or a release claim.

## Skill activation

The repository-root [SKILL.md](../../SKILL.md) is a portable instruction entrypoint with explicit user opt-in, task-scope freezing, evidence-aware completion, capability checks, exact-session preference, separate transfer approval, and safe manual fallback. It loads detailed contracts only as needed. Until native integration is verified, it must not promise an automatic resume, start provider CLIs, schedule jobs, or transmit workspace data.

An explicitly requested synthetic demonstration may run `python -m continuum.demo` from the repository root. It uses temporary local SQLite stores, fabricated identities and deterministic simulated receipts. It never operates on the user's real session or workspace.

## Offline interfaces

`FakeProvider` exposes simulated capability flags in the `fake:` namespace. Supported flags map to MOCKED, never VERIFIED; disabled flags and the external scheduler map to UNSUPPORTED. `SimulationController` connects the fake provider to the M1.3 durable store. It is an offline scenario driver, not the final native adapter interface.

| Operation | Expected behavior |
| --- | --- |
| activate / start | Require explicit simulation opt-in, a valid immutable request contract, and matching fake binding |
| turn_ended | Record a turn without declaring task completion |
| drain / checkpoint | Require a running/draining task and supported simulated pause; persist the checkpoint and wake intent atomically |
| begin_resume | Require the current WAITING snapshot, same binding, due wake and positive quota evidence; unknown/unavailable quota waits; unsupported observation/resume returns manual |
| launched / complete | Record simulated launch evidence; require every original completion criterion to pass |
| stop | Record cancellation, block or supersession; prevent subsequent stale actions |
| prepare_transfer / bind_destination | Require a separate explicit simulated approval, matching transfer intent and source/destination capability; fence the source and retain immutable request identity |

`StepResult` reports advanced, waiting, or manual with a reason and task snapshot. A stale task snapshot is rejected; durable mutations remain guarded by store revision CAS. Manual fallback for unavailable capabilities is non-mutating. Ambiguous operations during checkpoint block the task instead of producing a wake. The portable checkpoint carries synthetic references and criteria status, not actual artifact contents. In the current fake driver, source quiescence, destination session receipts and quota readiness are scenario inputs or deterministic synthetic evidence, not independently authenticated host observations.

## Verified scenarios and boundaries

The test suite covers repeated same-session continuation across store reopen, explicit cross-provider handoff across reopen, cancellation and stale snapshot rejection, incomplete completion criteria, unknown quota, due-time gating, unsupported capabilities and rejection of real bindings. The demo shows both successful paths without a pending wake after completion. See [M1.4 evidence](../../evidence/m1/skill-simulation.md).

No live provider, real quota collection, external process or workspace ownership, real approval ingress, scheduler, or actual artifact transfer is implemented or validated. A manual handoff is guidance, not persistence of live work or a guarantee that it will resume. M1.5 implements the [local operator interface](operator-contract.md) and structured journal events; M2–M5 implement the reserve, actual checkpoint and verified provider paths behind their existing gates.
