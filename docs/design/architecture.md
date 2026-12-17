# Architecture and core contracts

## Current Codex preview

| Responsibility | Implementation on main |
| --- | --- |
| Local commands and approval | [CLI](../../continuum/__main__.py) previews the fixed request, workspace, verifier, permissions and budget. [Native Runtime](../../continuum/runtime/native_workspace.py) owns the isolated checkout and App Server lifecycle for an approved task. |
| Native execution | Codex App Server owns model Turns, edits, conversation history and exact-ID Thread reopening. Continuum verifies the effective binding and requires Git, tool and independent test evidence for completion. |
| Durable authority | [Lifecycle](../../continuum/lifecycle.py) and [SQLite storage](../../continuum/store.py) record the original request, binding, checkpoint, revision and exclusive execution ownership. |
| Observation | [Shadow observation](../../continuum/quota_observer.py) stores scoped read-only data. [User systemd](../../continuum/systemd_wake.py) projects durable Wake state to a timer. The [live callback](../../continuum/runtime/native_live_continuity.py) verifies the read lease before querying. |
| Separate recovery execution | [The Canary Worker](../../continuum/runtime/native_canary.py) uses the original task, one-shot grant and fresh evidence. Live dispatch is disabled. The read callback only has a read lease. A separately gated handoff can queue a worker by exact booking after the read store closes. |

The installable preview reuses the core lifecycle and store. Product execution and transport live in `continuum/runtime`. Source-checkout experiments use the shared transport and retain their historical entry points. See the [project reassessment](../research/project-reassessment.md) for the internal boundaries and the [roadmap](../roadmap.md) for validation status.

## Original responsibility model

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

M1.2a design (offline contracts and M1.3 persistence implemented): an immutable RequestContract contains unique task ID, scope generation, original request/reference, resolved scope and completion criteria, global authorization limits and opt-in provenance. Separate ExecutionBinding contains provider, opaque account reference, exact session/workspace ID, execution configuration and authority fingerprints, binding ID and monotonic ownership epoch. ExecutionAttempt and event records track revision, attempt, timestamps, state, evidence and checkpoint/wake references. Bind initial interpretation once; a changed objective requires a newly authorized scope generation. A user-authorized transfer changes execution binding and epoch, not scope. Never use “latest session” to recover a managed task. The v1 reducer now separates the request from execution binding; see [lifecycle contract](lifecycle-contract.md) and [task portability](task-portability.md) for implemented versus planned boundaries.

## State machine

| State | Allowed transition / purpose |
| --- | --- |
| REGISTERED | Validated opt-in → RUNNING; invalid/missing permission → BLOCKED |
| RUNNING | Work proceeds; risk → DRAINING; evidence of completion → COMPLETED; explicit cancel → CANCELED |
| DRAINING | New risky operations gated; safe checkpoint → WAITING; unrecoverable uncertainty → BLOCKED; finished task → COMPLETED |
| WAITING | Persisted checkpoint and wake intent; quota not restored → WAITING; eligible wake → RESUMING |
| RESUMING | Verify identity, settings and workspace; successful launch → RUNNING; quota denial → WAITING; ambiguous external effects → BLOCKED |
| TRANSFERRING | Source fenced; no active execution binding; matching explicit intent and destination receipts → RESUMING; cancel/block/fail stops unattended activity |
| BLOCKED | No unattended execution until authorized resolution |
| COMPLETED / CANCELED | Terminal; invalidate all scheduled wakes |
| FAILED | Terminal for non-retryable errors; recovery requires explicit new authorization |

Cancellation and task-generation fences apply in every nonterminal state. The explicit transfer protocol has separate durable intent/ownership stages; ordinary resume transitions must never rebind the provider. External user changes to the session suspend the old generation unless clearly authorized. A normal turn completion is not proof of task completion. Completion must be recorded using host evidence and original criteria; ambiguity blocks or reports rather than guessing.

## Logical interfaces (language-neutral)

- ProviderAdapter: detectCapabilities, observeUsage, subscribeEvents, readSession, requestSafePause, resumeExactSession, readTaskOutcome. Every operation has capability, timeout and structured error semantics. Native goal integration is optional.
- BudgetPolicy: decide(usage snapshot, recent consumption, operation boundary, checkpoint estimate) -> allow / drain / wait / unknown with reason and uncertainty.
- TaskStore: compare-and-swap transitions, append event, read checkpoint, acquire/renew/release lease, persist wake intent atomically with waiting state.
- Scheduler: register/replace/cancel wake; idempotent delivery; reconcile on process or host restart.
- Agent handoff: a bounded message only at initialization, safe pause, resume or approved transfer where necessary, never per polling tick.
- TransferCoordinator (M5): authorize intent, reconcile source, fence source ownership, validate portable checkpoint/artifacts, bind and launch destination with fresh authority. Not a provider-selection or quota rotation engine.

## Invariants

One active managed execution per task generation across all bindings; no overlapping host turn or concurrent workspace writer. Terminal states cannot be resumed. No unapproved side effect or permission escalation. No automatic cross-provider/account transfer. Explicit transfer requires source quiescence, fresh destination authority and epoch fencing; lease expiry alone does not prove a source stopped. Unknown capability is not success. Durable state is source of truth for wake decisions, not schedule callbacks or transient stdout. A provider may not guarantee exactly-once external effects; reconcile rather than replay an ambiguous action.

The M1.3 offline SQLite store implements atomic state updates, revision CAS and restart persistence (see [storage contract](storage-contract.md)). The Codex preview adds bounded host ownership and scheduler evidence as described above. Packaging, broader host support and matched overhead measurement remain open.
