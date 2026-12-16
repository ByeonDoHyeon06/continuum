# Product specification

## Problem and hypothesis

Long AI agent tasks may span several processes or quota windows. Native session history can survive a restart while an operation remains unsettled or the original completion criteria remain unverified. Continuum's first product hypothesis is that preserving and independently checking the task across a real interruption improves the chance of completing it within the original authority and scope. This still needs live proof on a naturally quota-limited Codex task.

## Product promise

Continuum is an opt-in AI agent execution reliability layer, starting with Codex. It preserves the original task contract and owns the execution lifecycle, authorization and integrity checks, safe checkpoints and recovery, quota-limit handling, and independent completion verification. The same authorized request can span execution turns and quota windows.

Delegate inference, tools, file editing and native session persistence to the agent wherever its native implementation meets the contract. Continuum adds checks for task state, authority and completion that provide independent value. Compare the full workflow with native recovery before making broader claims about reliability, quality, time, or token overhead.

## User experience

For a real development task, resolve the user's request and approved scope once. Keep the same task identity, model, configuration, tools, sandbox and acceptance criteria at each resume.

Normal completion ends the run. After a verified natural usage-limit stop, seal a safe checkpoint and use any separately approved quota observation. Verify the reset evidence, then require distinct permission for the exact one-shot continuation of that Thread and check its result against the original criteria. Cancellation, scope or settings drift, unresolved effects, missing authority, and inconclusive evidence lead to a stopped task and manual recovery. Live Canary execution and automatic launch remain disabled during preparation. [Codex operating guide](integrated-continuity-rehearsal.md)

Optional task portability: the user may explicitly choose a different supported provider for the same unfinished task. Continuum must stop and reconcile the source, preserve the task contract and approved checkpoint/workspace, obtain fresh destination authorization, and start a new destination session. No automatic provider switching on quota exhaustion. Same-session resume remains the default. See [task portability](task-portability.md).

## Quality requirements

- No extra inference to monitor usage or calculate reserve.
- No forced smaller model, lower reasoning, omitted tests, shorter answer, or reduced acceptance criteria.
- A same-session resumed run must preserve user instructions, model/reasoning and permissions, including disallowed actions. A user-authorized transfer keeps scope and acceptance criteria but uses explicitly chosen destination settings and newly granted, non-expanding authority; quality equivalence must be evaluated separately.
- Controller must not reinterpret the task at every resume or ask a second model to decide routine control steps.
- Size and dependency count are engineering tradeoffs, not success metrics. Keep the user's setup and latency low; invest in complexity that demonstrates improved reliability or quality.

## Scope

The current scope is bounded Codex execution, reactive quota observation, safe checkpointing, exact-Thread continuation, and independent completion checks. [Delivery priorities and deferred product work](../roadmap.md#delivery-priorities)

Proactive quota prediction, multi-agent orchestration, cross-provider and cross-host execution await separate evidence and review. Provider limits and user-approved account, model, and permission boundaries apply throughout.
