# Architecture and core contracts

## Responsibility separation

    User / host agent
           |
    Skill (opt-in and small handoff protocol)
           |
    Continuum Core (deterministic state and policies)
       |           |             |
    Observer   Reserve engine   Lifecycle / recovery
       |                          |
    Provider adapter          Durable state + scheduler
       |
    Native agent session / quota / control APIs

The skill and runtime are separate concerns. The skill is portable instructions and entrypoint; runtime is optional where a native host can satisfy the same contract. Native Goals, hooks or auto-continue are adapters, not core dependencies. Packaging, language and transport are selected after feasibility; no web dashboard or central service is assumed.

## Task identity and immutable contract

Task record: schema version, unique task ID, provider and account reference (opaque, non-secret), exact original request or a secure reference, resolved scope and completion criteria, session/workspace ID, execution configuration fingerprint, authorization/approval envelope, task generation, timestamps, state, completion evidence, and last checkpoint reference. Bind initial interpretation once; changes require a new authorized generation. Never use “latest session” to recover a managed task.

## State machine

| State | Allowed transition / purpose |
| --- | --- |
| REGISTERED | Validated opt-in → RUNNING; invalid/missing permission → BLOCKED |
| RUNNING | Work proceeds; risk → DRAINING; evidence of completion → COMPLETED; explicit cancel → CANCELED |
| DRAINING | New risky operations gated; safe checkpoint → WAITING; unrecoverable uncertainty → BLOCKED; finished task → COMPLETED |
| WAITING | Persisted checkpoint and wake intent; quota not restored → WAITING; eligible wake → RESUMING |
| RESUMING | Verify identity, settings and workspace; successful launch → RUNNING; quota denial → WAITING; ambiguous external effects → BLOCKED |
| BLOCKED | No unattended execution until authorized resolution |
| COMPLETED / CANCELED | Terminal; invalidate all scheduled wakes |
| FAILED | Terminal for non-retryable errors; recovery requires explicit new authorization |

Cancellation and task-generation fences apply in every nonterminal state. External user changes to the session suspend the old generation unless clearly authorized. A normal turn completion is not proof of task completion. Completion must be recorded using host evidence and original criteria; ambiguity blocks or reports rather than guessing.

## Logical interfaces (language-neutral)

- ProviderAdapter: detectCapabilities, observeUsage, subscribeEvents, readSession, requestSafePause, resumeExactSession, readTaskOutcome. Every operation has capability, timeout and structured error semantics. Native goal integration is optional.
- BudgetPolicy: decide(usage snapshot, recent consumption, operation boundary, checkpoint estimate) -> allow / drain / wait / unknown with reason and uncertainty.
- TaskStore: compare-and-swap transitions, append event, read checkpoint, acquire/renew/release lease, persist wake intent atomically with waiting state.
- Scheduler: register/replace/cancel wake; idempotent delivery; reconcile on process or host restart.
- Agent handoff: a bounded message only at initialization, safe pause or resume where necessary, never per polling tick.

## Invariants

One active managed execution per task generation; no overlapping host turn. Terminal states cannot be resumed. No unapproved side effect or permission escalation. No automatic cross-provider/account transfer. Unknown capability is not success. Durable state is source of truth for wake decisions, not schedule callbacks or transient stdout. A provider may not guarantee exactly-once external effects; reconcile rather than replay an ambiguous action.

Runtime storage, implementation language and scheduler backend remain open decisions; required properties are atomic state updates, restart recovery, isolation, and measured low overhead.
