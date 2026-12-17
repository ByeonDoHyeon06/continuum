# Using the Codex-first MVP

## Install and check

Install from the candidate checkout with Python 3.11 or later and Git. Use a Python installation with pip and venv, such as the Ubuntu `python3-venv` package if you use the system interpreter. The authenticated runtime targets Ubuntu 24.04, Codex CLI 0.172.0 and an existing ChatGPT sign-in. Scheduled account observation additionally uses the user's systemd manager. The setup check reports local executables and leaves account verification until an explicitly approved run.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
continuum --version
continuum setup-status --provider codex --check-local
```

The development wheel is named `continuum-codex`. Build an installable artifact with `python -m pip wheel --no-deps --wheel-dir dist .` and install it in a fresh virtual environment with `python -m pip install --no-deps dist/continuum_codex-*.whl`. The installed command works from a separate Git project. Wheel publication and licensing are pending owner decisions.

## Run a project task

Choose a committed Git baseline and a committed `tests/test_*.py` verifier before the task. The model receives a disposable checkout of the committed baseline. Local uncommitted changes and automatic commits stay outside the workflow. Include any verifier support files outside `tests/` in the verifier declaration. The verifier and its dependencies remain read-only, while the task can modify the explicitly approved files.

Put the recurring inputs in an explicitly selected profile. The paths are relative to the project Git root. `workspace` is relative to the profile directory and defaults to that directory.

```toml
[native]
workspace = "."
changes = ["src/feature.py", "src/settings.py"]
context = ["docs/feature-contract.md"]
test = "test_feature.py"
verification_support = ["check_support.py"]
min_tests = 3
seconds = 180
max_turns = 2
task_ttl_seconds = 612000
```

```sh
continuum run-native --profile continuum.toml --preview \
  'Return the existing default when no value is provided.' \
  --require-text 'src/feature.py=return default_value'
```

Adapt the paths and checks to the project. The profile lists a write ceiling. The task still selects exact files through `--change` or its explicit `--require-text` paths. The preview binds the request, Git revision, permissions, test, profile digest and budgets. A profile holds no model routing, read consent, execution consent or activation flags. An optional second foreground Turn requires a verified unmet condition.

Repeat the same command without `--preview` and type `run` in a terminal. In scripts, use `--approve` with the full digest from the reviewed preview. Choose `--model` and `--effort` if the intended values differ from the local Codex settings. Model shell, network and automatic Git operations remain disabled in this mode.

## Inspect, collect and cancel

| Command | Purpose |
| --- | --- |
| `continuum status` | List tasks in the selected local database. |
| `continuum status --task TASK` | See the state, remaining Turn budget, a completed task's workspace, or the next scheduled observation. |
| `continuum history --task TASK` | Inspect redacted lifecycle events. |
| `continuum status --task TASK --recovery` | Verify and inspect the private workspace, checkpoint and exact native Thread. |
| `continuum cancel --task TASK --confirm` | Revoke a task and retire its projected timer when present. |

Inspect the completed workspace's Git diff and integrate the reviewed changes through your normal workflow. Ordinary status excludes the original request and Thread identifier; the private recovery view exposes both. Use the same `--db` argument if you selected a nondefault database. Otherwise state is under `${XDG_STATE_HOME:-$HOME/.local/state}/continuum/`. It retains the task database and managed checkouts.

## Wait for an observation

Add `--observe-on-limit` and supply a task lifetime in the profile or via `--task-ttl-seconds`. The explicit approval can cover at most one initial hint read and one scheduled read after a natural usage limit. Add `--allow-canary` only when you want to reserve a remaining slot inside the total Turn cap. A normal completion ends without a quota read. A limit with no valid booking leaves the checkpoint for manual recovery. An expired, missing or uncertain result stays stopped.

Inspect `status --task TASK` before the next observation. For a verified booked candidate, prepare exact one-shot consent with a separate preview:

```sh
continuum canary-approval --task TASK --seconds 30 --valid-after-read 90 --preview
```

Repeat with `--approve PREVIEW_DIGEST` before the observation is due. The preview identifies the stored booking and checkpoint and resolves a fixed expiry from the scheduled time. The separate authority is bounded by the task deadline. Neither this consent nor the account Advisory activates the shipped worker. Actual Canary and unattended execution remain disabled pending integrated live validation. See the [technical runbook](design/integrated-continuity-rehearsal.md#keep-approval-separate-from-the-60-second-evidence-window) for exact revision flags, timing and stop conditions.

## Upgrade or remove

Complete or cancel active and scheduled tasks before replacing the virtual environment or moving the checkout used by its callbacks. Retain the private state directory and reinstall the reviewed build in the same environment, or install it into a new one. Recheck task status with the same state path. Keep a backup of the private state after writers have stopped if it needs to survive a move. Uninstall the Python package separately from task state. Cancel pending work first and retain the SQLite journal and checkouts if recovery or audit is still needed.
