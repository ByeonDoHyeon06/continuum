<div align="center">

# Continuum

**Preserve the task. Respect the limit. Protect the quality.**

A provider-neutral agent skill and runtime designed to pause long tasks safely,<br />
resume the same session, and hand work to another agent when you choose.

[English](README.md) · [한국어](README.ko.md)<br />
[How it works](#how-it-works) · [Two ways to continue](#two-ways-to-continue) · [Project status](#project-status) · [Documentation](#documentation)

</div>

![Concept diagram: a running task saves a checkpoint before a usage limit and resumes in the next usage window.](assets/readme/task-trace.svg)

> [!NOTE]
> **In development.** This README shows the target experience. The current implementation is an offline core; real provider integrations, automatic resume, and live handoff are not yet verified. See the [roadmap](docs/roadmap.md) for current progress.

## How it works

Say you ask an agent to implement the next approved roadmap step and verify it. Continuum records which step you meant and what “done” requires. Even if the roadmap moves while the task is paused, the agent resumes that original step.

1. **Run.** Let the agent work normally. Monitor usage without extra model calls for routine polling.
2. **Checkpoint.** When a supported adapter detects that the task is approaching a limit, reserve enough capacity to reach a safe stopping point. Save the workspace reference, completed work, test evidence, and next action.
3. **Wait and resume.** Recheck quota and task state before reopening the exact session. If the host cannot resume it automatically, keep a checkpoint for manual recovery.
4. **Verify and stop.** Check the original acceptance criteria and clear pending resumes when the task completes or is canceled. Stop for approval when needed.

## Two ways to continue

| | Resume a session | Hand off a task |
| --- | --- | --- |
| **Example** | Codex → same Codex session | Codex → new Claude Code session |
| **What carries forward** | Exact session and its execution settings | Original goal, acceptance criteria, verified workspace reference, changes, test evidence, and next action |
| **When** | After quota returns, if the environment supports automatic resume | Only when you choose the destination and grant it fresh task-specific permission |

Continuum does not rotate accounts, switch models behind your back, or reuse one agent’s permissions in another. A checkpoint helps the next session recover the work. It does not copy the source model’s conversation or internal state.

## Project status

Codex CLI / App Server, Claude Code, and Gemini CLI are initial targets, not a compatibility guarantee. The first planned live checks are exact Codex session resume, then explicit same-host Codex → Claude Code handoff. Gemini CLI follows. Cross-host and hosted interfaces are outside the initial scope. See the [compatibility policy](docs/design/compatibility.md) for the evidence needed to support each capability.

The release bar is practical: compare against native resume, measure duplicate work and recovery cost, and show that the finished work still passes the same checks. See the [evaluation criteria](docs/design/evaluation.md).

## Documentation

| Start here | What it covers |
| --- | --- |
| [Roadmap](docs/roadmap.md) | Milestones, current progress, and release gates |
| [Product](docs/design/product.md) | Task scope, behavior, and guarantees |
| [Architecture](docs/design/architecture.md) | Core lifecycle, provider adapters, and saved state |
| [Task portability](docs/design/task-portability.md) | Checkpoint format, ownership, and explicit transfer |
| [Documentation index](docs/README.md) | Detailed milestone plans and research |
