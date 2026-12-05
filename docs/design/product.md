# Product specification

## Problem and hypothesis

Long AI agent tasks may span several subscription or API quota windows. A reactive restart can recover session history, but may leave an incomplete tool operation, ambiguous completion state, or duplicated work. Continuum tests whether intentionally reserving capacity for a safe handoff improves completion reliability or reduces recovery cost without degrading final quality.

The hypothesis is not yet proven. Native reactive resume may already be sufficient in some environments; use it when it meets the contract more efficiently.

## Product promise

Continuum manages when and, only on explicit user request, where a task runs, not what the model reasons about. It is an opt-in, platform-neutral Agent Skill backed by deterministic control logic where needed. The same authorized request may span many execution turns and quota windows. Completion, explicit cancellation, conflicting scope changes or a required approval stop automatic execution.

## User experience

Example: activate the skill with “다음 로드맵 단계 진행해 줘”. Resolve the next incomplete stage once (using repository evidence), capture the original request and resolved scope, and preserve the normal agent's model, configuration, tools, sandbox and acceptance criteria. Subsequent resumes refer to that same task identity, not the next current roadmap stage.

When capacity is sufficient, the skill stays quiet. When exhaustion is likely, choose a suitable safe boundary, prepare a compact handoff, persist and schedule, and wait. At wake time, check the actual quota and task authority. Continue the same task; finish with the requested result and cancel pending wakes. If automatic resume cannot be supported, clearly report the missing capability and provide manual recovery.

Optional task portability: the user may explicitly choose a different supported provider for the same unfinished task. Continuum must stop and reconcile the source, preserve the task contract and approved checkpoint/workspace, obtain fresh destination authorization, and start a new destination session. No automatic provider switching on quota exhaustion. Same-session resume remains the default. See [task portability](task-portability.md).

## Quality requirements

- No extra inference to monitor usage or calculate reserve.
- No forced smaller model, lower reasoning, omitted tests, shorter answer, or reduced acceptance criteria.
- A same-session resumed run must preserve user instructions, model/reasoning and permissions, including disallowed actions. A user-authorized transfer keeps scope and acceptance criteria but uses explicitly chosen destination settings and newly granted, non-expanding authority; quality equivalence must be evaluated separately.
- Controller must not reinterpret the task at every resume or ask a second model to decide routine control steps.
- Size and dependency count are engineering tradeoffs, not success metrics. Keep the user's setup and latency low; invest in complexity that demonstrates improved reliability or quality.

## Scope

In scope: usage observation, reserve policy, checkpoint, scheduling, session continuation, explicit same-host task transfer (after validation), completion and cancellation, capability adapters, observability, evaluation. Coding and non-coding agent tasks are both relevant when the host supports the required controls.

Out of scope initially: multi-agent orchestration, automatic provider/account switching, quota-driven rotation, unauthorized model substitution, cross-host orchestration (initially), a hosted management service, independent planning or memory product, bypass of provider limits. Extensions require evidence that they serve continuity rather than scope creep.
