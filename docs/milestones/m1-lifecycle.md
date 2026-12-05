# M1 — Request lifecycle and skill contract

Status: offline implementation gate passed and merged via PR #13. Real-provider gates remain open. Depends on: accepted M0 offline disposition.

## Work packages

- M1.1 — Implemented in-memory; strict serialization/decoding added in M1.3. Define versioned TaskContract, event and capability schemas. Separate request identity, host session identity, task generation and execution attempt.
- M1.2 — Implemented and locally tested; live authorization ingress and host fencing pending; local revision CAS added in M1.3. Implement deterministic lifecycle reducer, transition validation, terminal-state guard and scope/approval metadata. Freeze resolved intent once; handle user amendment as explicit new generation.
- M1.2a — Implemented and locally tested before persistence: correct the single-binding v1 design: separate immutable request/scope from execution binding and ownership epoch, define transfer intent and portable checkpoint schema, preserve same-session exact binding and add mock stale-owner/cancellation/authorization tests. No live transfer implementation. See [task portability](../design/task-portability.md).
- M1.3 — Implemented and locally tested (offline): SQLite durable task store with strict typed decoding, revision CAS, journal, atomic checkpoint/wake and transfer/ownership updates, unique grant/intent IDs and corruption/version rejection. See [storage contract](../design/storage-contract.md). Migration/repair, authenticated live ingress and actual workspace/process ownership remain pending.
- M1.4 — Implemented and locally tested offline: root SKILL.md, minimal opt-in/manual handoff protocol, fake-provider capability reporting, durable simulation controller, and reproducible same-session/explicit-transfer demo. See [skill contract](../design/skill-contract.md). No live provider or scheduler.
- M1.5 — Implemented and locally tested: minimal offline operator CLI (status/history/cancel/demo), allowlisted structured journal events, consistent snapshot, explicit revision-bound cancellation, fake-lineage guard and no implicit database creation. See [operator contract](../design/operator-contract.md).

## Implementation evidence

[Lifecycle contract v1](../design/lifecycle-contract.md) and [local test evidence](../../evidence/m1/lifecycle.md). 21 tests passed on Python 3.13.5 (11 regression, 10 portability), with the original 117 state/action subcases and stale-owner tests for 13 actions across three ownership states. [M1.2a evidence](../../evidence/m1/portability.md). Request identity and ownership separation, portable checkpoint digest, explicit intent and candidate handoff verified in memory. M1.3 adds 14 tests (35/35 total), including independent connection contention, injected write failure, process exit before commit, reopen, stale wake and transfer lineage. See [storage evidence](../../evidence/m1/storage.md). M1.4 adds 10 integration tests (45/45 total), covering repeated same-session continuation, explicit fake transfer, restart persistence, unsupported capability fallback, incomplete completion, stale snapshots and cancellation. See [M1.4 evidence](../../evidence/m1/skill-simulation.md). M1.5 adds 10 operator tests (55/55 total) and verifies all offline exit criteria below; see [gate review and evidence](../../evidence/m1/operator.md). Host skill discovery and actual agent compliance remain untested. No live provider, authenticated approval, actual scheduler or host process/workspace isolation yet.

## Verification and gate

- [x] Transition-table/property tests cover every state and illegal edge.
- [x] Exact task identity and original scope survive multiple mock resume attempts; no re-resolution or later milestone execution.
- [x] Explicit cancel, new conflicting request and completion permanently fence stale generations; fake transfer/ownership tests demonstrate same request identity, separate binding/epoch, no silent authority expansion, old-owner wake/event rejection and cancellation safety.
- [x] Normal turn completion is not conflated with verified task completion.
- [x] No model calls in core lifecycle decisions; authorization metadata never expands.
- [x] Skill activation and manual fallback tested on fake host; storage restart tests pass.

Contracts: [architecture](../design/architecture.md), [security](../design/security.md). No provider support claim from mocked tests.
