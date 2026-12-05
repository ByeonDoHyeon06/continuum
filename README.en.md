<div align="center">

<img src="assets/readme/continuum-mark.svg" width="72" height="72" alt="" />

# Continuum

**Keep going when quota returns.**

Continuum saves long-running agent work before a usage limit interrupts it, then resumes the exact session when quota returns. When you choose a different agent, it hands over the work with a checkpoint that agent can verify.

[한국어](README.md) · [English](README.en.md)<br />
[Workflow](#workflow) · [Resume a session](#resume-a-session) · [Hand off the task](#hand-off-the-task) · [Documentation](#documentation)

</div>

<p align="center">
  <picture>
    <source media="(max-width: 640px)" srcset="assets/readme/task-trace-mobile.svg" />
    <img src="assets/readme/task-trace.svg" width="100%" alt="An active session and a continued session connected by a verified checkpoint." />
  </picture>
</p>

## Workflow

> Finish this refactor and run the tests. If you approach a usage limit, pause at a safe point and continue when quota returns.

Continuum keeps the original request and acceptance criteria fixed. It **runs, checkpoints, waits, resumes, and verifies** the same task. Cancel the task, or leave an approval unresolved, and automatic execution stops.

## Resume a session

![A Codex session saves its state and resumes under the same session ID once quota returns.](assets/readme/session-replay.svg)

As Codex approaches a usage limit, Continuum saves progress at a safe boundary. When quota returns, it checks that the task is still eligible to continue and reopens the exact session. If automatic resume is unavailable, the checkpoint is ready for a manual restart.

## Hand off the task

![Codex hands off a checkpoint containing the goal and work state to a new Claude Code session.](assets/readme/task-transfer.svg)

When you move a task from Codex to Claude Code, the new session receives the goal, workspace state, test evidence, and next action. It verifies the work before continuing. **You choose the destination and grant it fresh permission.** Continuum does not rotate accounts or switch models in response to a limit.

## Documentation

[Compatibility](docs/design/compatibility.md) · [Task portability](docs/design/task-portability.md) · [Architecture](docs/design/architecture.md) · [Evaluation](docs/design/evaluation.md) · [All docs](docs/README.md)

<sub>Release-preview copy assumes the roadmap is complete. Illustrations depict the intended workflow, not recorded output or benchmarks. For current implementation and validation status, see the [roadmap](docs/roadmap.md) and [compatibility policy](docs/design/compatibility.md).</sub>
