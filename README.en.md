<div align="center">

<img src="assets/readme/continuum-mark.svg" width="64" height="64" alt="Continuum" />

# Continuum

**Let an agent's work outlive its session.**

A task continuity layer that manages work state, authorization, and checkpoints while preserving native Codex execution.

[한국어](README.md) · [English](README.en.md)<br />
[Getting started](#getting-started) · [Validation](#validation) · [How it works](#how-it-works) · [Roadmap](#roadmap)

</div>

> **Experimental Preview** — Currently undergoing bounded live validation on Ubuntu 24.04.4 / Codex CLI 0.172.0. Quota-driven automatic resume is not enabled.

## Why Continuum?

Once you assign a task to an agent, a usage limit or process exit should not require you to explain the task again and manually reconstruct its state.

Continuum preserves the original request and acceptance criteria as a task contract, bound to the exact native session and workspace. It does not reimplement the agent. Codex owns inference, file editing, and native session persistence; Continuum manages execution boundaries and task continuity.

The current priority is a **Codex-only reactive resume** path. Proactive quota prediction and cross-agent handoff are deferred.

## Getting started

The current execution modes are experimental source-checkout features, not a supported installed product. Use Python 3.11+, Git, and the validated Codex CLI 0.172.0 environment. Actual execution requires existing ChatGPT authentication and explicit approval.

```bash
git clone https://github.com/ByeonDoHyeon06/continuum.git
cd continuum

# Run synthetic scenarios (no model calls)
python3 -m continuum demo

# Check the local Codex environment
python3 -m continuum setup-status --provider codex --check-local
```

### Native development tasks

`run-native` creates an isolated workspace from an approved Git commit and records the original request, change scope, and acceptance criteria. Codex edits files through its built-in tools, while Continuum independently checks the specified tests and changes.

The following previews the task used in the [live development trial](evidence/live/native-workspace/second-development.md).

```bash
python3 -m continuum run-native --preview 'Add a manual recovery status hint.' \
  --change experiments/live/experimental_runtime.py \
  --change tests/test_experimental_runtime.py \
  --require-text experiments/live/experimental_runtime.py=manual_recovery_required \
  --require-text tests/test_experimental_runtime.py=test_status_exposes_manual_recovery_required \
  --test test_experimental_runtime.py --min-tests 14
```

Preview sends no model Turn. For actual execution, remove `--preview`, review the displayed execution scope, and type `run` to approve. The default mode uses one owned Thread, one model Turn, explicitly approved files, and one named test command. The experimental `--max-turns 2` option in [PR #38](https://github.com/ByeonDoHyeon06/continuum/pull/38) permits a second Turn on the same Thread only when independent verification identifies an unmet condition. Model shell execution, network access, external service changes, permission escalation, automatic commits, and pushes are excluded. Results remain in the isolated workspace.

The Experimental Continuity opt-in shows the foreground Turn limit and total task lifetime in the approval preview. A slot reserved for resume stays outside the foreground budget. A confirmed natural limit can prepare a checkpoint and approved read-only observation. Live Canary dispatch is disabled. [Workflow and project-default proposal](docs/design/integrated-continuity-rehearsal.md)

### Managing tasks

```bash
python3 -m continuum status
python3 -m continuum status --task TASK_ID
python3 -m continuum cancel --task TASK_ID --confirm
python3 -m continuum status --task TASK_ID --recovery
```

Native mode manages the default state location and task ID automatically. Recovery output may contain private request text and session identifiers; keep it private.

- [Native workspace mode](docs/design/codex-native-workspace.md) — preview, execution scope, and cancellation
- [Single-artifact Experimental Runtime](docs/design/codex-experimental-runtime.md) — bounded artifact generation
- [Local registration CLI](docs/design/operator-contract.md#use-the-current-registration-cli) — registration, status, and cleanup without execution

## Validation

Status as of December 15, 2026. PR #36 merged the default runtime. The multi-Turn Pilot was exercised on its experimental branch. Each result applies to the authorized isolated trial in its evidence.

| Capability | Status | Evidence |
| --- | --- | --- |
| Single-artifact execution and acceptance checks | Live validated | [First Runtime run](evidence/live/experimental-runtime/first-live.md) |
| Native multi-file edits and test execution | Live validated | [Development reattempt](evidence/live/native-workspace/second-development.md) |
| Active Turn cancellation | Live validated (before first edit) | [Cancellation trial](evidence/live/native-workspace/active-cancellation-after-trust-fix.md) |
| Safe pause and exact-Thread recovery | Live validated (injected stop signal) | [Recovery trial](evidence/live/controller-restart/first-live.md) |
| Post-checkpoint Controller crash and repeated recovery | Live validated (isolated fixture) | [Recovery follow-ups](evidence/live/controller-restart/follow-up.md) |
| 5-hour / 7-day quota reads and Shadow persistence | Live validated (read-only) | [Shadow observation](evidence/live/quota-performance/shadow-60s.md) |
| systemd scheduled reads and duplicate rejection | Separate live trials | [Scheduled read](evidence/live/scheduled-quota/report.md) · [Consumed-Wake replay](evidence/live/scheduled-quota/consumed-wake.md) |
| Natural-limit checkpoint → scheduled observation | Offline validated | [Integration fixture](evidence/live/native-workspace/continuity-offline.md) |
| Multi-Turn execution management | Live validated · conditional second Turn on the same Thread | [First live Pilot](evidence/live/native-workspace/first-pilot.md) |
| Pilot development acceptance | Failed · independent review confirmed a status contract error | [Failure analysis](evidence/live/native-workspace/first-pilot-follow-up.md) |
| User timer after terminal closure | Live validated for one synthetic Wake | [Terminal closure trial](evidence/live/systemd/terminal-close.md) |
| Account Advisory | Live validated · verified account, one read-only query | [Advisory measurements](evidence/live/quota-performance/account-advisory.md) |
| Experimental Continuity | One live development task completed in one Turn · synthetic Wake delivered a live Advisory read · natural-limit workflow unverified · Canary disabled | [First integrated use](evidence/live/native-workspace/first-integrated.md), [Scheduled measurements](evidence/live/scheduled-quota/advisory-retry.md) |

### Measured results

| Trial | Observation |
| --- | --- |
| First Experimental Runtime | 14.30 s · 1 Turn · verified single artifact |
| Native development reattempt | 18.75 s · 1 Turn · two files edited · 14 tests passed |
| Active Turn cancellation | 18.74 ms from interrupt submission to terminal event |
| Scheduled quota read | 1.129 s from due time to callback entry · 1 read · 0 model Turns |

These are individual trial observations, not average performance or improvements over native Codex. Actual provider quota charges are unknown. The [initial native development rejection](evidence/live/native-workspace/first-development.md) due to configuration integrity checking is preserved as well.

## How it works

```mermaid
flowchart TD
    A["Original request · criteria · approval"] --> B["Native Codex execution"]
    B --> C{"Verify terminal outcome"}
    C -->|Criteria met| D["Complete"]
    C -->|Verified usage-limit stop| E["SQLite checkpoint"]
    C -->|Unsettled effects or settings drift| F["Block · manual review"]
    E --> G["Current: wait for manual recovery"]
    E -.-> H["Under validation: scheduled quota observation"]
    H -.-> I["Goal: authorized exact-Thread resume"]
```

The native runtime implements manual recovery for a verified usage-limit termination; that behavior has not yet been exercised against a natural limit live. Dashed edges mark integration work and future goals.

- **Task contract:** Persist the original request, acceptance criteria, execution scope, and exact Thread/Turn.
- **Native execution:** Codex owns inference and file edits. Continuum checks approved scope, operation receipts, Git changes, and tests.
- **Recovery and scheduling:** SQLite is the source of truth; Wakes and Leases fence duplicate work. Parking both App Server and Controller during a long wait has been exercised in a separate scheduled-read trial.
- **Quota observation:** Reset hints are distinct from execution permission. Unknown account/model applicability or unsettled effects are never treated as authorization.

## Roadmap

The immediate goal is a Codex MVP in which an authorized development task can encounter a natural usage limit, then continue in the exact same session to its original acceptance criteria without further operator intervention.

| Stage | Scope |
| --- | --- |
| Current | Bounded native execution, checkpoints, Shadow observation, scheduling and recovery foundations |
| Next | Successful Pilot completion, natural-limit and reset observation, one-shot continuation validation |
| MVP | Actual unattended resume, installation and removal, host lifecycle verification |
| Later | Comparison with native capabilities, reconsideration of proactive prediction, Claude Code / Gemini CLI and explicit handoff |

The fixed 15% proactive stop policy reduced forced-stop cases in the [M6.2 synthetic comparison](evidence/m6/comparison.md) but increased total simulated elapsed time by 21.29%, failing the preregistered gate. It has not been adopted. Real cross-agent handoff is also unverified; hitting a limit never authorizes an account or model switch.

See the [development roadmap](docs/roadmap.md) for milestones and authorization boundaries.

## Documentation

[Architecture](docs/design/architecture.md) · [Codex MVP](docs/design/codex-reactive-mvp.md) · [Pilot design](docs/design/native-continuity-pilot.md) · [Compatibility](docs/design/compatibility.md) · [Live validation gates](docs/design/live-validation-gates.md) · [Task portability](docs/design/task-portability.md) · [Evaluation](docs/design/evaluation.md) · [Documentation index](docs/README.md)

<sub>Continuum is an experimental project under development. Quota-driven automatic resume, recovery after reboot or suspend, and supported distribution have not completed validation.</sub>
