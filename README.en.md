<div align="center">

<img src="assets/readme/continuum-mark.svg" width="68" height="68" alt="" />

# Continuum

**Preserve the state and approved scope of a Codex task.**

Run Codex in an isolated Git workspace and retain the original request, completion criteria, and Thread.<br />
Verify the resulting changes against the approved scope and a named test.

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

Run from a source checkout with Python 3.11 or newer and Git. Authenticated execution was tested on **Ubuntu 24.04 with Codex CLI 0.172.0**. Real tasks require existing ChatGPT authentication and explicit approval. Scheduled observation uses the user systemd manager.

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
  --change experiments/live/experimental_runtime.py \
  --require-text 'experiments/live/experimental_runtime.py=Inspect the saved task state before continuing.' \
  --test test_experimental_runtime.py --min-tests 14 \
  --model gpt-6.2-sol --effort default
```

Review the source commit, writable files, model and reasoning settings, execution budget, and test. To run the task, repeat the command without `--preview` and type `run` to approve it. Changes stay in the isolated workspace for review.

The default run uses one Thread, one model Turn, an approved set of files, and one named test command. The model runs with shell access, network access, permission escalation, automatic commits, and pushes disabled. See the [usage guide](docs/design/integrated-continuity-rehearsal.md#reuse-project-defaults) for multiple Turns, scheduled observation consent, and reusable project options.

### 3. Manage a task

| Command | What it shows or does |
| --- | --- |
| `python3 -m continuum status` | List managed tasks |
| `python3 -m continuum status --task TASK_ID` | Inspect state, remaining budget, and next observation |
| `python3 -m continuum status --task TASK_ID --recovery` | Inspect the checkpoint, workspace, and exact Thread for manual recovery |
| `python3 -m continuum cancel --task TASK_ID --confirm` | Revoke the task approval and remove its booking when present |

Continuum assigns task IDs and a default local state path. If you specified `--db` for a run, use the same path for status and recovery. Recovery output can contain private request text and session identifiers.

## How it works

```mermaid
flowchart TD
    A["Task preview and user approval"] --> B["Codex runs in an isolated workspace"]
    B -->|Changes and independent test verified| C["Complete"]
    B -->|Verified usage-limit stop| D["SQLite checkpoint"]
    D -->|Separate read approval| E["Scheduled quota observation"]
    D --> F["Inspect for manual recovery"]
    E -.->|Offline validated| G["Approved same-Thread resume"]
```

Codex edits files and runs model Turns. Continuum preserves the approved scope and completion criteria, and checks the exact Thread and workspace before resuming. Scheduled observation is read-only and confers no execution authority. See the [natural-limit recovery guide](docs/design/integrated-continuity-rehearsal.md#from-a-terminal-limit-to-scheduled-observation) for operator status and the `canary-approval` procedure.

## Validation

| Capability | Evidence |
| --- | --- |
| Native file editing and independent completion | One live Turn completed an integrated development task, with 14 named tests and four independent preview cases passing. [First integrated use](evidence/live/native-workspace/first-integrated.md) |
| Pausing and recovering the same Thread | Live trials covered an injected stop, Controller restart, forced exit after checkpoint, and repeated recovery. [Restart trial](evidence/live/controller-restart/first-live.md) · [Follow-ups](evidence/live/controller-restart/follow-up.md) |
| Scheduled quota observation | A synthetic Wake delivered one live read, with account matching, SQLite reopen, and duplicate rejection. [Advisory retry](evidence/live/scheduled-quota/advisory-retry.md) |
| Canary after a usage-limit stop | Offline coverage includes checkpoint-specific preapproval, a 60-second freshness check, one execution reservation, exact Thread recovery, and independent completion. [Canary validation scope](docs/design/integrated-continuity-rehearsal.md#keep-approval-separate-from-the-60-second-evidence-window) |

The first integrated development task took **21.90 seconds** at the CLI in that trial. The records also preserve the [initial configuration-integrity block](evidence/live/native-workspace/first-development.md), the [multi-Turn task that failed its completion check](evidence/live/native-workspace/first-pilot-follow-up.md), and the [first scheduled Advisory failure](evidence/live/scheduled-quota/advisory-first.md).

The next live gate is to capture a natural limit during real development work, verify the checkpoint and scheduled observation, and complete the original task with one separately approved same-Thread resume. The fixed 15% proactive stop policy remains **NO-GO** after the [M6.2 synthetic comparison](evidence/m6/comparison.md).

## More documentation

[Usage and recovery](docs/design/integrated-continuity-rehearsal.md) · [Compatibility](docs/design/compatibility.md) · [Architecture](docs/design/architecture.md) · [Roadmap](docs/roadmap.md) · [Documentation index](docs/README.md)
