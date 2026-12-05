<div align="center">

<img src="assets/readme/continuum-mark.svg" width="64" height="64" alt="" />

# Continuum

Continuum saves an agent’s progress before it hits a usage limit.<br />Resume in the same session when quota returns, or hand the task to another agent when you choose.

[한국어](README.md) · [English](README.en.md)<br />
[Workflow](#workflow) · [Resume a session](#resume-a-session) · [Hand off the task](#hand-off-the-task) · [Documentation](#documentation)

</div>

<p align="center">
  <picture>
    <source media="(max-width: 640px)" srcset="assets/readme/task-trace-mobile.svg" />
    <img src="assets/readme/task-trace.svg" width="100%" alt="An illustration showing one task moving from execution to checkpoint to resume." />
  </picture>
</p>

## Workflow

> Finish this refactor and make sure the tests pass. If you approach a usage limit, pause at a safe point and pick up where you left off.

1. **Run.** Record the original task and its acceptance criteria.
2. **Checkpoint.** As the limit approaches, wrap up the active step safely and save the changes, test results, and next action.
3. **Resume.** When quota returns, pick up from the checkpoint and verify the result against the original acceptance criteria.

## Resume a session

There is no need to explain the task again. Where automatic resume is available, Continuum rechecks the task and quota before reopening the exact session that started the work.

![An example of Codex session S-014 saving a checkpoint, waiting for quota recovery, and resuming the same session.](assets/readme/session-replay.svg)

Where automatic resume is unavailable, use the checkpoint to continue manually. Automatic execution stops if you cancel the task or a new approval is required.

## Hand off the task

Moving a task from Codex to Claude Code opens **a new session with the same goal**. The receiving agent checks the changes and test results before picking up the remaining work.

![Codex hands a checkpoint containing the goal, changes, test results, and next action to a new Claude Code session.](assets/readme/task-transfer.svg)

You choose the destination and grant its permissions. Hitting a limit never triggers an automatic model or account switch.

## Documentation

- [Roadmap](docs/roadmap.md) · [Compatibility](docs/design/compatibility.md): development status and validation by environment
- [Architecture](docs/design/architecture.md) · [Task portability](docs/design/task-portability.md): how sessions and checkpoints carry work forward
- [Evaluation](docs/design/evaluation.md) · [Documentation index](docs/README.md): evaluation plan and detailed docs

<sub>This release preview illustrates the experience after the [roadmap](docs/roadmap.md) is complete. Diagrams and session logs are examples, not recorded runs.</sub>
