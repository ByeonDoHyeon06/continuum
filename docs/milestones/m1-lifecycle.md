# M1 — Request lifecycle and skill contract

Status: in progress (offline only). Depends on: accepted M0 offline disposition.

## Work packages

- M1.1 — Implemented in-memory; strict serialization/decoding deferred to M1.3. Define versioned TaskContract, event and capability schemas. Separate request identity, host session identity, task generation and execution attempt.
- M1.2 — Implemented and locally tested; authorization ingress and durable fencing pending. Implement deterministic lifecycle reducer, transition validation, terminal-state guard and scope/approval metadata. Freeze resolved intent once; handle user amendment as explicit new generation.
- M1.3 — Add durable task store with compare-and-swap semantics; design migration and corruption handling.
- M1.4 — Implement opt-in skill entrypoint and minimal agent protocol; build fake provider adapter with deterministic completion/block/cancel events. Keep skill instructions concise and progressively load references.
- M1.5 — Add a minimal operator interface (status/cancel) and structured local events.

## Implementation evidence

[Lifecycle contract v1](../design/lifecycle-contract.md) and [local test evidence](../../evidence/m1/lifecycle.md). 11 tests passed on Python 3.13.5, including 117 state/action subcases. No live provider, store, actual wake, or cross-process isolation yet. All milestone gates below remain open until end-to-end fake-host and storage verification.

## Verification and gate

- [ ] Transition-table/property tests cover every state and illegal edge.
- [ ] Exact task identity and original scope survive multiple mock resume attempts; no re-resolution or later milestone execution.
- [ ] Explicit cancel, new conflicting request and completion permanently fence stale generations.
- [ ] Normal turn completion is not conflated with verified task completion.
- [ ] No model calls in core lifecycle decisions; authorization metadata never expands.
- [ ] Skill activation and manual fallback tested on fake host; storage restart tests pass.

Contracts: [architecture](../design/architecture.md), [security](../design/security.md). No provider support claim from mocked tests.
