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
