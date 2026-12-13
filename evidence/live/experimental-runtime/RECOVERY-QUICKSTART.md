# Manual recovery

## Inspect status

Run these commands from the reviewed Continuum source checkout. Set `trial_db` to the operator-supplied database path and replace `TASK` with the task ID.

```sh
python3 -m continuum status --db "$trial_db"
python3 -m continuum status --db "$trial_db" --task TASK --generation 1
```

- `draining` means verification is still in progress.
- `blocked` means the task is unresolved.
- `waiting` means a usage-limit checkpoint is parked for manual recovery.

Verify external effects independently of the task state. If you need to request cancellation, use the current revision in place of `REV`. Verify separately that the task has stopped.

```sh
python3 -m continuum cancel --db "$trial_db" --task TASK --generation 1 --revision REV --confirm
```

## Check pending effects

After the foreground Controller exits, inspect the recovery details and keep the output private.

```sh
python3 -m continuum status --db "$trial_db" --task TASK --generation 1 --recovery
```

The output can show the exact native Thread, the terminal Turn when known, the dedicated profile, and a verified checkpoint or draft when available. Cross-check native history, tool and write receipts, and the local worktree. Stop and manually reconcile any missing or uncertain effect. An unidentified effect leaves you unable to tell whether repeating the work would duplicate a change or skipping it would leave work incomplete.

## Continue in Codex

Consider manual continuation only after confirming that the exact native Thread is idle in the original dedicated profile, that the original settings are in place, and that all effects have been accounted for. If a verified draft is available, use it as a reference for manual editing. The draft tool is available only in the Runtime.
