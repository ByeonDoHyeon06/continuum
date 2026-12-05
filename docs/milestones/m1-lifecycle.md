# M1 — Request lifecycle and skill contract

Status: in progress (offline only). Depends on: accepted M0 offline disposition.

## Work packages

- M1.1 — Implemented in-memory; strict serialization/decoding deferred to M1.3. Define versioned TaskContract, event and capability schemas. Separate request identity, host session identity, task generation and execution attempt.
- M1.2 — Implemented and locally tested; authorization ingress and durable fencing pending. Implement deterministic lifecycle reducer, transition validation, terminal-state guard and scope/approval metadata. Freeze resolved intent once; handle user amendment as explicit new generation.
- M1.2a — Implemented and locally tested before persistence: correct the single-binding v1 design: separate immutable request/scope from execution binding and ownership epoch, define transfer intent and portable checkpoint schema, preserve same-session exact binding and add mock stale-owner/cancellation/authorization tests. No live transfer implementation. See [task portability](../design/task-portability.md).
- M1.3 — Implemented and locally tested (offline): SQLite durable task store with strict typed decoding, revision CAS, journal, atomic checkpoint/wake and transfer/ownership updates, unique grant/intent IDs and corruption/version rejection. See [storage contract](../design/storage-contract.md). Migration/repair, authenticated live ingress and actual workspace/process ownership remain pending.
- M1.4 — Implement opt-in skill entrypoint and minimal agent protocol; build fake provider adapter with deterministic completion/block/cancel events. Keep skill instructions concise and progressively load references.
- M1.5 — Add a minimal operator interface (status/cancel) and structured local events.

## Implementation evidence

[Lifecycle contract v1](../design/lifecycle-contract.md) and [local test evidence](../../evidence/m1/lifecycle.md). 21 tests passed on Python 3.13.5 (11 regression, 10 portability), with the original 117 state/action subcases and stale-owner tests for 13 actions across three ownership states. [M1.2a evidence](../../evidence/m1/portability.md). Request identity and ownership separation, portable checkpoint digest, explicit intent and candidate handoff verified in memory. M1.3 adds 14 tests (35/35 total), including independent connection contention, injected write failure, process exit before commit, reopen, stale wake and transfer lineage. See [storage evidence](../../evidence/m1/storage.md). All milestone gates below remain open until end-to-end fake-host and operator verification. No live provider, authenticated approval, actual scheduler or host process/workspace isolation yet.

## Verification and gate

- [ ] Transition-table/property tests cover every state and illegal edge.
- [ ] Exact task identity and original scope survive multiple mock resume attempts; no re-resolution or later milestone execution.
- [ ] Explicit cancel, new conflicting request and completion permanently fence stale generations; fake transfer/ownership tests demonstrate same request identity, separate binding/epoch, no silent authority expansion, old-owner wake/event rejection and cancellation safety.
- [ ] Normal turn completion is not conflated with verified task completion.
- [ ] No model calls in core lifecycle decisions; authorization metadata never expands.
- [ ] Skill activation and manual fallback tested on fake host; storage restart tests pass.

Contracts: [architecture](../design/architecture.md), [security](../design/security.md). No provider support claim from mocked tests.
