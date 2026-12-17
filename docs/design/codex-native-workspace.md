# Experimental native Codex workspace

This mode is separate from the existing single-artifact draft experiment. A native Codex Turn edits a disposable Git checkout using the built-in file editing path. Keep shell tools, MCP, Goals, plugins, network, permission escalation and operator approval requests closed. Continuum treats a native command during the Turn, a new file-edit operation after cancellation intent, or an unverified operation receipt as a blocked result. No commit, push, promotion into the caller's checkout, or restart of the Turn is part of this mode.

Use Codex named filesystem profiles with an explicit workspace and no network. The edit profile excludes Git metadata and host-private state. File scope is also checked against the approved inventory after the Turn. For the first mode, a single named Python unittest file is verified through the official App Server `command/exec` API under a second read-only profile, after the exact Turn is idle. The test profile keeps the workspace read-only and allows writes only in a private scratch directory removed after execution. It uses fixed argv, no shell, a short timeout and finite output. Continuum does not offer the model a command executor. The approved test's expected count and required text in approved files independently supplement the model's completion report. Compare the Git manifest before and after the test. Record any unverified effect as blocked.

Use the same SQLite journal, attempt fence, capture and manual recovery as before. A revision-checked cancel closes Continuum admission and sends at most one native interrupt for the exact Turn as soon as its identity is confirmed, including when an edit is in progress. Require terminal and persisted idle evidence, settled effects, a stable approved manifest and owned process exit before declaring cancellation. A late or unresolved operation blocks even after an interrupt acknowledgement. A verified typed usage-limit termination can persist a manual-only checkpoint with partial changes and no Wake.

The native-mode preview derives the committed source and model/effort, shows the full grant, then asks once. It creates a private default registry, isolated checkout and generated task ID only after approval. Import only the native model and reasoning settings from the user configuration, never permission, MCP, executable, hook, provider or entitlement settings. Keep source checkout changes and untracked files out of the managed copy. Include up to 64 KiB of committed text from the approved paths in the Turn, alongside the exact recorded request. Bind file hashes to the preview. The read context lets the model use native file editing with shell tools disabled. Retain the copy for manual inspection. Existing explicit CLI forms remain supported.

## Independent completion verification

Apply the same gate to one or two foreground Turns and to a later Canary. The preview pins the fixed Python unittest command and local interpreter identity, the committed `tests/` tree and any additional committed files named by repeatable `--verification-support FILE` options. Review the verifier and identify supporting code and fixtures outside `tests/` before granting approval. Keep the code under test in the task's edit scope as needed. Select a different verifier if its supporting files cannot be identified or must be changed by the task.

The model's edit profile keeps the verification tree and declared support read-only. Scope overlap is rejected at preview. The controller verifies the exact committed files, modes and content before native work, around the read-only check and at finalization. A missing or changed verification contract cannot support completion or an approved resume. Python starts in isolated mode with the standard-library unittest runner before adding the checkout to its import path. Tests can exercise the changed implementation.

Developers can ask Codex to write normal tests in approved paths outside the protected verifier tree. Those changes are task artifacts. Choose pre-existing, separately protected tests as the independent completion check. The historical development trial below predates the common gate.

## References and evidence boundary

[App Server lifecycle and command execution](https://learn.chatgpt.com/docs/app-server) · [Codex permission profiles](https://learn.chatgpt.com/docs/permissions) · [Codex approval and sandbox controls](https://learn.chatgpt.com/docs/agent-approvals-security)

The prototype and permission preflight are offline preparations. Authenticated workspace edits, active Turn interruption and real usage-limit parking need their own approved live evidence.

## CLI and default workspace

```sh
python3 -m continuum run-native --preview 'Add a manual recovery status hint.' \
  --change experiments/live/experimental_runtime.py \
  --change tests/test_experimental_runtime.py \
  --require-text experiments/live/experimental_runtime.py=manual_recovery_required \
  --require-text tests/test_experimental_runtime.py=test_status_exposes_manual_recovery_required \
  --test test_experimental_runtime.py --min-tests 14
```

For an approved live attempt, omit `--preview` and type `run` after inspecting the preview, or supply the exact preview digest through `--approve`. A changed Git commit, effective model, change scope, test, deadline or database changes the digest. If the local configuration has no model to reuse, specify the approved model with `--model`. The managed copy is cloned from the previewed local commit, without the caller's working changes or configured remotes. The source checkout is never updated. The database and managed copies live under `${XDG_STATE_HOME:-$HOME/.local/state}/continuum` unless the operator selects a different DB. Git hooks, submodules, checkout symlinks and project-local Codex configuration are excluded from this profile.

Use `python3 -m continuum status` to list tasks, `status --task ID` for one task, and `cancel --task ID --confirm` for cancellation. The controller resolves generation 1 and the current revision for this mode and the existing SQLite transition checks that exact revision. A verified canceled checkpoint can be inspected with `status --task ID --recovery`. Keep its output private. Earlier explicit registration and single-file forms retain their contracts.

## Proposed first native development run

Add a machine-readable `manual_recovery_required` field to Experimental Runtime status. It should be true for verified manual-only waiting and unresolved blocked states, and false for normal completion and active or canceled tasks. The field carries no request text, path or native identity and does not change registration-only output or execution authority. Add a regression named `test_status_exposes_manual_recovery_required` that exercises both true states and at least one false state.

Use one isolated local checkout at an approved commit, the existing ChatGPT account, approved model and effort from preview, at most one persistent Thread and one explicit model Turn, and 120 seconds including one fixed App Server verification command with a 15-second cap. Approved artifacts are only `experiments/live/experimental_runtime.py` and `tests/test_experimental_runtime.py`. Require both modified regular files with no staging, correct boolean behavior, at least 14 tests passing in the existing file-specific suite, and localized human review of the actual diff. The provider edits both files with its native tool. The controller invokes the named local test once under the dedicated read-only profile. Allow zero retries, scheduling, quota RPCs, commits and pushes. Stop on settings or path drift, unexpected tool requests, unknown operation receipts, or budget exhaustion. Preserve a verified natural limit as a manual checkpoint if it occurs without induced load.

## Proposed active cancellation run

Use a separate, newly approved single-Thread run with the same 120-second limit and independent workspace. After the foreground controller emits its redacted exact-Thread Turn-start line, use another terminal to issue `cancel --task ID --confirm` once while that Turn is active. The plan allows one native interrupt, zero additional Turns, zero quota RPCs and zero automatic retries. Record the SQLite cancel intent, the interrupt submission or advance to a terminal race, the exact terminal and idle receipts, and the settled scope of any Git changes. Start no verification command after cancel. A new edit receipt after intent, lost receipt or uncertain child exit is an unresolved result. If the Turn is already terminal when cancellation reaches the controller, classify the trial as a missed active window and do not repeat under that approval.

## Offline evidence on the pinned runtime

On Ubuntu 24.04.4 with Codex 0.172.0, start an unsigned App Server in a private network namespace with a disposable workspace, one visible marker, one sibling marker and one Git-directory marker. The returned edit profile had the expected roots, omitted temporary write roots, `networkAccess: false` and approval policy `never`. The initial sandboxed command could not launch because it could not see the Codex executable. Adding read permission for that exact installed binary supported command launch without granting its parent directory.

Both profiles then read the workspace marker and denied reads of the sibling and Git markers. The edit profile created an in-workspace file. The verification profile refused workspace writes, and Python could create a temporary subdirectory only in the approved scratch directory. Running the actual file-specific verification command through that profile passed its existing 13 tests in 1.340 seconds. The unsigned metadata probe required forced process teardown after closing stdin. These observations exercise profile and command behavior only. They give no evidence of normal authenticated shutdown or that a live Turn will safely cancel. The tagged source plans built-in file editing separately from shell tool enablement. [Codex 0.172.0 tool plan](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/tools/spec_plan.rs#L1288) [Codex 0.172.0 edit tool registration](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/tools/spec_plan.rs#L1483)
