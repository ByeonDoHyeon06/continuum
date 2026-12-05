# Checkpoint, scheduling and recovery

## Checkpoint contract

Capture the exact task identity and generation, provider/session/workspace identifiers, immutable scope reference, original acceptance criteria, confirmed completed work, current work and next safe action, pending tests, unresolved blockers, tool-operation receipts or uncertainty, configuration fingerprint, checkpoint version/time and planned wake. For code work, include repository root, branch/worktree and observed revision or dirty-state manifest without forcing a commit. Non-code work should capture artifact references and write status. Preserve native history; do not duplicate full transcripts or create repeated model summaries.

The controller captures deterministic facts externally. Use a bounded model-assisted handoff only when semantic state is missing and capacity permits. Treat summaries as supplementary evidence, never as authorization or replacement for the source request. Sensitive contents follow the security policy.

## Portable checkpoint extension

The same provider-neutral checkpoint contract serves both exact-session resume and explicitly approved cross-provider transfer. M1 defines its schema; M3 captures deterministic artifacts and evidence. Preserve native history locally for resume, but do not export it by default. Include verified artifact manifest and separate source binding/ownership epoch; see [task portability](task-portability.md). A checkpoint reference alone does not prove the destination can recover its contents.

## Safe stopping

Prefer host-declared safe boundaries (after a tool result, before a new operation, after an atomic save). Do not terminate an active external side effect blindly. Drain if possible; if quota is unexpectedly exhausted, persist last known checkpoint and classify ambiguous operations. Inspect workspace/external receipts before resuming; do not automatically roll back, commit, force-push, or replay mutations. An interruption during a non-idempotent operation may require human review.

M3.1 [cooperative drain](drain-contract.md) implements a synthetic fenced event episode with explicit quiescence, settlement and deadline checks. Forced or uncertain interruption blocks without a new wake. M3.2 adds [durable shared-workspace capture](capture-contract.md) for explicitly allowed disposable Git artifacts and synthetic receipts; actual host quiescence, mandatory revalidation on resume, recovery and independent artifact restoration remain gated.

## Durable same-session resume protocol

1. Atomically persist checkpoint, WAITING state and wake intent.
2. Reconcile scheduler registration (outbox or equivalent). A failure to register must be visible and retryable without a model call.
3. On wake, acquire a per-task lease/fencing token and re-read task generation, execution binding, ownership epoch and terminal state.
4. Recheck quota, session identity, authorization, model settings, workspace state and active execution.
5. Resume the exact session and task using a minimal continuation signal; never submit a fresh interpretation of the initial request.
6. Confirm launch from a host receipt/event. If outcome is ambiguous, reconcile before retrying; never assume successful execution or retry a non-idempotent mutation.
7. On confirmed completion/cancellation, invalidate wake intent and cancel registered wakes. Stale callbacks must no-op even if external cancellation fails.

Use durable scheduler primitives available in the host (OS jobs, supported native automation, or a managed process). Document power/sleep/network requirements and whether wake can occur without a running machine. Do not imply local automation can execute while its required host is off. The system must reconcile after restart; exact timing is not guaranteed.

## Explicit transfer protocol (planned M5)

Transfer is a separate operation, not a resume fallback. Quiesce and reconcile source, fence old binding/wake, obtain fresh destination authorization, create a new session, validate the approved portable checkpoint and workspace, and continue the same request. If source or destination execution is ambiguous, block and reconcile rather than retry or roll back automatically. See [task portability](task-portability.md).

## Stop rules

Required user approval, changed scope, unsafe or missing workspace, authentication loss, missing resume identity, repeated failures with bounded retry budget, or unverifiable permissions → BLOCKED. Quota unavailability → WAITING, within user-approved time/retry limits. Explicit cancellation → CANCELED regardless of scheduled jobs. No unlimited recurring job by default.

Fault injection: crash before/after checkpoint and registration, duplicate and out-of-order wakes, process crash after launch, stale generation, user cancel during wake, clock jump, host sleep/restart, dirty workspace, missing session, ambiguous external action, native auto-resume race, multiple quota windows and terminal-state replay.

## M3.3 extension

[Bounded handoff](handoff-contract.md) adds a pure exact-session continuation candidate and separate explicit local transfer preview from the durable capture. Notes are optional and untrusted, original text digest and criteria preserved. No model call or prompt submission. Reconciliation, revalidation and real host authorization remain gated.

## M3.4 restart reconciliation

[Restart reconciliation](reconciliation-contract.md) adds an explicit transactional recovery path for durable synthetic captures. Recheck exact host/source evidence and workspace; do not reissue ambiguous launches or replay mutations. Captured-checkpoint direct wake/launch/denial and transfer paths are blocked pending their reconciled integration. No actual process or scheduler control; legacy fixtures remain separate.

## M4.1 offline scheduler selection

The [pull scheduler](scheduler-contract.md) uses existing transactional SQLite wakes as authoritative outbox; rebuilds an advisory registration projection and revalidates exact callbacks. No OS service or host launch. A due ticket is not a lease or quota permission. Durable launch fencing remains M4.2.

## M4.2 offline lease extension

[Lease coordinator](lease-contract.md) atomically claims a due ticket in SQLite, then commits RESUMING and an issued command digest before returning the one-shot native continuation candidate. An ambiguous issued outcome cannot be reissued on lease expiry. No real host call or independently authenticated launch evidence.

## M4.3 durable quota recheck

[Quota coordinator](quota-recheck-contract.md) persists exact policy, probe and attempt before accepting a mocked response. A complete fresh fixed-policy ALLOW is composed with one-shot lease issuance; other outcomes atomically defer or block with bounded retry and original authorization deadline. No live provider read or actual scheduler.

## M4.4 synthetic host lifecycle

[Host lifecycle](host-lifecycle-contract.md) persists task-fenced holds in the journal, excludes unavailable hosts from the pull projection, invalidates interrupted probes without resetting their budget and requires fresh host/workspace/authority revalidation before returning to ordinary quota checking. Explicit intervention, revocation or ambiguous issued launch blocks; cancellation and exact completion criteria retire wake state. No OS listener or unattended host operation.

## M4.5 composed trials

[Offline E2E contract](e2e-contract.md) tests the composed M2–M4 paths through three quota cycles of the same task, comparing actual fixture output against an independent reference. No live dispatch or new controller. Real Codex-to-Codex verification and live gates remain open.
