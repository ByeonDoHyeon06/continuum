# Checkpoint, scheduling and recovery

## Checkpoint contract

Capture the exact task identity and generation, provider/session/workspace identifiers, immutable scope reference, original acceptance criteria, confirmed completed work, current work and next safe action, pending tests, unresolved blockers, tool-operation receipts or uncertainty, configuration fingerprint, checkpoint version/time and planned wake. For code work, include repository root, branch/worktree and observed revision or dirty-state manifest without forcing a commit. Non-code work should capture artifact references and write status. Preserve native history; do not duplicate full transcripts or create repeated model summaries.

The controller captures deterministic facts externally. Use a bounded model-assisted handoff only when semantic state is missing and capacity permits. Treat summaries as supplementary evidence, never as authorization or replacement for the source request. Sensitive contents follow the security policy.

## Safe stopping

Prefer host-declared safe boundaries (after a tool result, before a new operation, after an atomic save). Do not terminate an active external side effect blindly. Drain if possible; if quota is unexpectedly exhausted, persist last known checkpoint and classify ambiguous operations. Inspect workspace/external receipts before resuming; do not automatically roll back, commit, force-push, or replay mutations. An interruption during a non-idempotent operation may require human review.

## Durable resume protocol

1. Atomically persist checkpoint, WAITING state and wake intent.
2. Reconcile scheduler registration (outbox or equivalent). A failure to register must be visible and retryable without a model call.
3. On wake, acquire a per-task lease/fencing token and re-read generation and terminal state.
4. Recheck quota, session identity, authorization, model settings, workspace state and active execution.
5. Resume the exact session and task using a minimal continuation signal; never submit a fresh interpretation of the initial request.
6. Confirm launch from a host receipt/event. If outcome is ambiguous, reconcile before retrying; never assume successful execution or retry a non-idempotent mutation.
7. On confirmed completion/cancellation, invalidate wake intent and cancel registered wakes. Stale callbacks must no-op even if external cancellation fails.

Use durable scheduler primitives available in the host (OS jobs, supported native automation, or a managed process). Document power/sleep/network requirements and whether wake can occur without a running machine. Do not imply local automation can execute while its required host is off. The system must reconcile after restart; exact timing is not guaranteed.

## Stop rules

Required user approval, changed scope, unsafe or missing workspace, authentication loss, missing resume identity, repeated failures with bounded retry budget, or unverifiable permissions → BLOCKED. Quota unavailability → WAITING, within user-approved time/retry limits. Explicit cancellation → CANCELED regardless of scheduled jobs. No unlimited recurring job by default.

Fault injection: crash before/after checkpoint and registration, duplicate and out-of-order wakes, process crash after launch, stale generation, user cancel during wake, clock jump, host sleep/restart, dirty workspace, missing session, ambiguous external action, native auto-resume race, multiple quota windows and terminal-state replay.
