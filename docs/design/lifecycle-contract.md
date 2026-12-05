# Lifecycle contract v1 (offline)

Implemented slice M1.1–M1.2: immutable Python dataclasses and pure reducer. The wire serialization/strict decoding and persisted-state validation belong to M1.3; no untrusted provider event should be passed directly into the reducer.

- Task identity: task_id + generation. A changed request needs new opt-in; SUPERSEDE cancels the old record, never modifies the old scope.
- Event fence: task_id, generation, revision, attempt; revision increases on each accepted event. Time is integer UTC epoch seconds; authorization is valid strictly before expires_at. Initial START and WAKE each consume one attempt. LAUNCHED acknowledges a resume attempt rather than granting permission. A pending launch that expires or is ambiguous requires reconciliation.
- Binding: provider, opaque account reference, exact session, workspace, config and authority fingerprints must match when starting, waking, acknowledging a launch or recording completion. Fingerprints are references from a trusted controller, not proof of authorization themselves.
- Checkpoint: CHECKPOINT requires checkpoint and wake references. DEFER/QUOTA_DENIED preserve the checkpoint and replace the wake. WAKE requires a matching current wake and positive quota evidence from a trusted caller; it clears the wake in the candidate state. References must later be durable and unique; store CAS and scheduler fencing are not yet implemented.
- Completion: COMPLETE requires a trusted receipt reference and all original criteria, not merely TURN_ENDED. Terminal states reject all events. BLOCKED cannot resume automatically; authorized replacement or cancellation is required.
- Capability status is UNKNOWN by default, with separate unsupported, mocked and verified values. This does not assert any provider supports the feature.

The reducer computes a candidate, not an executable instruction. M1.3 must validate loaded state, authenticate ingress evidence at the controller boundary, and persist events and revision changes atomically; M4 must enforce exclusive launch ownership, reconcile receipts and durable wake intents before external effects. No model inference or I/O in reduce/register. See [test evidence](../../evidence/m1/lifecycle.md).

## Planned M1.2a correction (not implemented)

Before M1.3 persistence, separate immutable request/scope identity from execution binding, add ownership epoch to event fencing, and define portable checkpoint v1 and explicit transfer-intent schemas. Ordinary resume retains exact binding checks. No implicit rebinding or automatic provider selection. The tests cited above cover the existing single-binding v1 only; new mock tests are required before durable persistence. See [task portability](task-portability.md).
