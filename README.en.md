<div align="center">

<img src="assets/readme/continuum-mark.svg" width="68" height="68" alt="" />

# Continuum

**An AI agent execution reliability layer, starting with Codex.**

Keep a development task’s request, authority, and completion criteria intact. Codex works in an isolated Git workspace.<br />
Continuum records execution state and checks the resulting changes against the approved scope and independent verification.

[한국어](README.md) · [Quick start](#quick-start) · [How it works](#how-it-works) · [Validation](#validation)

<picture>
  <source media="(max-width: 600px)" srcset="assets/readme/native-preview-mobile.png" />
  <img src="assets/readme/native-preview.png" width="800" alt="run-native preview showing one editable file, the named verifier, one foreground Turn with a 120-second limit, and network access disabled." />
</picture>

<sub>Execution scope excerpted from an actual <code>run-native --preview</code>.</sub>

</div>

> **Experimental Preview** · A real development task completed through Codex and passed independent verification. Same-Thread resume after a naturally occurring usage limit still needs live validation. Live Canary and automatic resume are disabled.

## Quick start

### 1. Check your local environment

Use Python 3.11 or newer and Git. Run the commands below from the checkout, or install with `python -m pip install .` in a virtual environment and use the `continuum` command. Authenticated execution currently requires **Ubuntu 24.04 and Codex CLI 0.172.0**. Real tasks require existing ChatGPT authentication and explicit approval. Opting into scheduled observation also requires a user systemd manager.

```bash
git clone https://github.com/ByeonDoHyeon06/continuum.git
cd continuum

python3 -m continuum setup-status --provider codex --check-local
python3 -m continuum demo
```

The environment check and synthetic demo make no model calls or quota queries.

### 2. Preview a task

This example asks Codex to add a next-step hint when a task Controller is unavailable. For your own task, supply the request, the files it can change, and the checks it should pass.

```bash
python3 -m continuum run-native --preview \
  'Add a next-step hint when the task Controller is unavailable.' \
  --change continuum/runtime/experimental_runtime.py \
  --require-text 'continuum/runtime/experimental_runtime.py=Inspect the saved task state before continuing.' \
  --test test_experimental_runtime.py --min-tests 14 \
  --model gpt-6.2-sol --effort default
```

Review the source commit, writable files, model and reasoning settings, execution budget, and test. To run the task, repeat the command without `--preview` and type `run` to approve it. In a noninteractive shell, pass the full digest from the preview with `--approve`. Execution starts from the previewed Git commit, and changes stay in the isolated workspace for review.

Choose the independent completion test from committed `tests/`. Declare verifier support elsewhere with `--verification-support FILE`. Both scopes stay read-only during the task. New development tests can be task artifacts outside those scopes. The default run uses one Thread, one model Turn, an approved set of files, and one named test command. Model shell access, networking, privilege escalation, automatic commits, and pushes are disabled. A second foreground Turn requires remaining approval and an independently verified unmet check. Reuse project settings with [project TOML](docs/design/integrated-continuity-rehearsal.md#reuse-project-defaults) and `--profile continuum.toml`. The preview shows the resolved files and budget.

### 3. Manage a task

| Command | What it shows or does |
| --- | --- |
| `python3 -m continuum status` | List managed tasks |
| `python3 -m continuum status --task TASK_ID` | Inspect state, remaining budget, and next observation |
| `python3 -m continuum status --task TASK_ID --recovery` | Inspect the checkpoint, workspace, and exact Thread for manual recovery |
| `python3 -m continuum cancel --task TASK_ID --confirm` | Revoke the task approval and remove its booking when present |

Continuum assigns task IDs and a default local state path. If you specified `--db` for a run, use the same path for status and recovery. Recovery output can contain private request text and session identifiers.

Authenticated scheduled observation requires `--experimental-continuity`, `--activate-continuity-observation`, an overall task lifetime, and explicit read permissions. If a limit occurs, inspect the task state and scheduled time. `canary-approval` records consent for an exact recovery candidate. Live model execution through the Worker is currently disabled. [Usage and recovery procedure](docs/design/integrated-continuity-rehearsal.md)

## How it works

```mermaid
flowchart TD
    A["Task preview and user approval"] --> B["Codex runs in an isolated workspace"]
    B -->|Changes and independent test verified| C["Complete"]
    B -->|Verified usage-limit stop| D["SQLite checkpoint"]
    D -->|Separate read approval| E["Scheduled quota observation"]
    D --> F["Inspect for manual recovery"]
    E -.->|Separate approval and offline validation| G["Same-Thread Canary"]
```

- **Codex App Server** owns file editing, model Turns, session history, and exact Thread recovery.
- **Continuum Runtime** binds the request, authority, and workspace. It checks tool receipts, Git changes, and the named verifier before recording completion.
- **SQLite and user systemd** persist checkpoints, bookings, and execution ownership, and deliver read callbacks, respectively. Account Advisory observations go to Shadow state. Model execution authority is checked separately. [Architecture](docs/design/architecture.md#current-codex-preview)

## Validation

| Evidence level | Verified scope |
| --- | --- |
| Live development | Real development tasks exercised native file edits and independent completion checks. The multi-Turn Pilot verified a second Turn on the same Thread. That Pilot task failed independent acceptance. [First integrated use](evidence/live/native-workspace/first-integrated.md) · [Pilot result](evidence/live/native-workspace/first-pilot.md) |
| Live execution control | Trials used an injected stop to recover the same Thread, restart a Controller after saving a checkpoint, and recover repeatedly. A separate trial verified active cancellation before the first edit. [Restart follow-ups](evidence/live/controller-restart/follow-up.md) · [Active cancellation](evidence/live/native-workspace/active-cancellation-after-trust-fix.md) |
| Live read | A synthetic Wake delivered one real account Advisory read with account matching, SQLite reopen, and duplicate rejection. [Scheduled Advisory trial](evidence/live/scheduled-quota/advisory-retry.md) |
| Offline integration | Protocol fixtures reproduce the limit path. A separate Worker checks the exact checkpoint, a 60-second observation window, and one-shot execution authority, then checks independent completion on the same Thread. [Worker evidence](evidence/live/native-workspace/canary-worker-offline.md) |

**Current development** focuses on the installable Codex-first MVP. Integrated validation will cover a natural usage limit, checkpoint, reset observation, and one separately approved same-Thread Canary that meets the original completion criteria. Live Canary and unattended launch are disabled. The fixed 15% proactive stop policy remains **NO-GO** in the synthetic comparison. [Roadmap](docs/roadmap.md) · [M6.2 result](evidence/m6/comparison.md)

## More documentation

[Usage and recovery](docs/design/integrated-continuity-rehearsal.md) · [Compatibility](docs/design/compatibility.md) · [Project reassessment](docs/research/project-reassessment.md) · [Documentation index](docs/README.md)
