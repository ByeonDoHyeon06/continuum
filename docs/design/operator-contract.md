# Offline operator contract (M1.5)

The operator is local and simulation-only. It never contacts a provider or schedules a wake. Run from the repository root with Python 3.11+ (tested locally on Linux/Python 3.13.5).

```sh
python -m continuum demo
python -m continuum status --db /private/simulation/state.db --task task --generation 1
python -m continuum history --db /private/simulation/state.db --task task --generation 1
python -m continuum cancel --db /private/simulation/state.db --task task --generation 1 --revision 3 --at 5 --confirm
```

The demo uses temporary stores and does not leave a database for subsequent commands. The other examples require an existing private simulation store populated through the Python simulation API; the path, task ID, generation, revision and simulated timestamp above are illustrative. There is no live activation or task launcher CLI. `--at` is explicit simulated UTC epoch seconds, not a trusted clock. Cancel requires an explicit confirmation and the exact revision observed by the operator. It fails closed if the task changed, and never cancels a real provider.

## Output and consistency

Status returns schema_version, simulation mode, state, generation, revision, attempt budget, ownership epoch, timestamps, checkpoint presence, wake due time, pending-transfer and terminal flags. History includes that same snapshot and an ordered list of committed journal revisions with allowlisted action labels and timestamps. No raw journal payload, prompt, criterion, account, session, path, grant or receipt reference is returned. Runtime failures produce a generic error; command-line argument parsing and shell history may still expose supplied arguments. Use opaque synthetic IDs only.

The store reads task, wake, binding/intent lineage and history in one SQLite read transaction. History checks contiguous revisions and payload digests, not full semantic replay or tamper-proof audit. Non-fake binding or destination lineage is rejected. Cancellation uses the existing event reducer and revision CAS, atomically retiring any pending wake or transfer. A terminal state cannot be changed. The operator opens existing initialized private databases only; missing/empty stores are not created/initialized by inspection or cancellation. SQLite may manage WAL sidecars, so status/history are logically read-only rather than filesystem read-only.

The operator is an offline developer tool, not authenticated live authorization. No native agent events, real credentials, actual artifact capture, external scheduler, or host/process ownership is implemented. Cross-platform security and storage migration remain later work.

See [evidence](../../evidence/m1/operator.md) and [skill contract](skill-contract.md).

## Codex MVP operator surface before live activation

Use the existing CLI and private SQLite contract. Register a request with explicit confirmation, a bounded grant and a request digest. The registration creates an isolated non-executing binding with no native session or quota authority. The lifecycle rejects execution and transfer from that binding. Status lists only these operator registrations when no task is supplied, and the existing task-specific simulation commands keep their contracts. No timer is created by registration. Cancel and cleanup retire only registrations in this lane, preserve their audit and do not touch a user's workspace, native history or systemd units. Systemd integration remains under the existing release gates.

### Use the current registration CLI

Run the module from a trusted source checkout or the extracted Codex bundle. Packaging and extraction can occur without Codex authentication. Use one private data directory for registrations. The setup check runs only local version and user-manager diagnostics.

```sh
install -d -m 700 "$HOME/.local/state/continuum"
python3 -m continuum setup-status --provider codex --check-local
python3 -m continuum register --db "$HOME/.local/state/continuum/tasks.db" --task demo \
  --workspace ./project --request-file ./request.txt --expires-in 1800 --confirm
python3 -m continuum status --db "$HOME/.local/state/continuum/tasks.db"
python3 -m continuum status --db "$HOME/.local/state/continuum/tasks.db" --task demo --generation 1
python3 -m continuum history --db "$HOME/.local/state/continuum/tasks.db" --task demo --generation 1
python3 -m continuum cancel --db "$HOME/.local/state/continuum/tasks.db" \
  --task demo --generation 1 --revision 0 --confirm
python3 -m continuum cleanup --db "$HOME/.local/state/continuum/tasks.db" --confirm
```

Register stores the request digest, workspace scope and expiry. It does not store the request file's text, actual account or native Thread ID. `live_execution_authorized=false` and empty `next_recheck_at` and `next_resume_at` fields are expected. A simulated task still returns its stored `wake_due_at`. When the live gate is accepted, its clock and reason fields can be mapped to the same status surface.

For manual recovery, inspect history and settle unknown effects before using a separately identified, idle native Thread. The registration CLI acquires no native Thread and never fabricates an exact ID. Explicit cleanup retires only Codex registrations and retains history. Remove the installed bundle folder when finished. No OS units are created by this CLI, so this command does not manage the user's systemd units. Safe removal of a future production timer projection is a release acceptance case.

### Participate during normal Codex use

1. Keep using the native Codex CLI or app with the existing sign-in, model and settings. There is no Continuum setup or command on the normal path. The optional local `setup-status` command only checks compatibility.
2. If a usage limit occurs naturally, let Codex finish any built-in retry and preserve the session and worktree. Record the approximate UTC time, what provider error was shown and whether there are unsettled tools or effects. Keep an exact Thread ID and Turn ID in a private note only if their supported source exposes them. A message in the UI is a signal to investigate. Mark structured `usageLimitExceeded`, final native retry state and exact Turn as unknown if you cannot see them. Avoid posting raw history, account identifiers, credentials, task text or tool payloads.
3. Share a redacted note with the operator. Report whether the evidence came from native UI or a structured App Server stream. The operator can prepare a read-only reset observation only when the affected account and observed scope can be matched and a natural limit and usable reset hint are present. Previously approved sampling permits at most one preparation read plus six scheduled reads across both windows, each within 30 seconds, with no Turn or automatic retry. Sample 2–5 minutes before, 1–2 minutes after, and once around +5 minutes only if the limit persists. The grant expires at +6 minutes. Reset evidence, reported clearance and actual model admission are tracked separately. [Natural reset protocol](codex-parked-wake-validation.md#natural-reset-observation-protocol)
4. Use `register`, `status`, `cancel` and `cleanup` only if you want to rehearse local registration and cleanup. Today's CLI creates no managed Codex Thread and does not attach to the native session or start an OS timer. A future, separately approved live command would launch a dedicated owned Thread only for explicitly opted-in tasks. The native session remains the ordinary way to use Codex. [Proposed live workflow](codex-reactive-mvp.md#cli-and-operator-flow)
