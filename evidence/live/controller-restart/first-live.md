# First live Controller restart trial

**PASS for one graceful Controller and App Server restart after an injected pause.** Codex CLI 0.172.0 completed one persistent test thread in 15.901 s using two explicit turns, one interrupt and zero automatic retries. The live quota policy was disabled. Existing ChatGPT authentication was mounted read-only into the isolated App Server. The test used no paid API, credit operation, external tool, user thread or OS scheduler registration.

[Sanitized measurements](first-live.json). The [executed driver](../../../experiments/live/controller_restart_live.py) is pinned to commit `875ac35cf621b60106f9f2ddfb946183250ed5bf` with SHA-256 `9b17ced7320033c84038b5e6d86169a86900ffdb41a8cd275790c8818b9c1360`. The pre-run offline suite passed 385 tests. A new execution of the following command requires separate authorization and a new output path.

```sh
python3 -m experiments.live.controller_restart_live --run-approved --evidence /tmp/continuum-controller-new-trial.json
```

## Recovery and completion

1. The first Controller verified A's exact contents and durable intent and receipt, and observed the completed writable tool item before holding the read-only barrier. It observed the matching terminal `interrupted` event, verified idle through `thread/read` and monitored a one-second quiet window. The pinned Codex handler cancels the held read-only callback at the terminal transition. There were zero unsettled writable fixture operations.
2. The Controller atomically persisted the task state, checkpoint and wake in the existing SQLite store. It verified the persisted capture before shutting down. The App Server exited normally, then the Controller exited with status 0. At that boundary the task was `waiting` with one wake and zero leases.
3. A separate Controller process received the durable directory and phase name. It opened the existing store and verified the checkpoint and journal lineage, original request and completion contract, workspace identity and Git manifest, A's bytes and operation receipts, and the saved execution binding. It received no prior checkpoint hash or work state via IPC and did not read the previous worker's measurements.
4. The Controller used the exact stored Thread ID. Native read and resume matched the persisted history commitment, interrupted turn and original request. All 13 tracked execution settings matched, including model `gpt-6.2-sol`, approval policy and reviewer, sandbox, permission profile, workspace and instruction sources, and both configuration files. The protocol returned null effort and tier on both sides. Effective backend defaults could not be independently measured.
5. SQLite admitted one lease for the exact wake. Reconciliation verified the binding, idle history and workspace before committing the one permitted dispatch. The match between the native start response and the turn-started event was bound to that issued command before the driver allowed B. Native history then showed a completed B and final `DONE`. The independent artifact check found exact A and B bytes, one receipt per write and an unchanged A manifest. Duplicate calls, lost fixture work and unsettled fixture effects were all zero. The final task was `completed` with zero active wakes and zero leases. The second App Server and Controller also exited normally.

## Timings

| Measurement | Observed |
| --- | ---: |
| Interrupt request to terminal Turn | 13.873 ms |
| Interrupt request to verified idle | 20.380 ms |
| Checkpoint capture, commit and persisted read | 45.859 ms |
| Interrupt request to checkpoint, including the quiet window | 1.071 s |
| Checkpoint to old Controller exit, including old App Server shutdown | 58.243 ms |
| Old / new App Server shutdown | 25.331 / 34.158 ms |
| New Controller process launch to initialization | 104.833 ms |
| Durable state revalidation after initialization | 43.401 ms |
| Exact-ID native resume RPC | 45.038 ms |
| Native resume request through history and binding verification | 45.464 ms |
| Resume admission and durable dispatch issue | 53.692 ms |
| Admission start through reconciled native launch | 113.014 ms |
| Admission start through independently verified and committed completion | 6.420 s |
| Whole trial including both process shutdowns | 15.901 s |

Lease acquisition preceded native preflight. The admission timer begins after native reattachment and includes the review and issue of the previously claimed lease. The native resume RPC timer excludes App Server startup. The measurement blocks overlap.

## Token observations

The most recent cumulative native counters were **10,800** after Turn 1 and **32,822** after Turn 2. The final cumulative notification reported **32,733 input**, **89 output**, **21,504 cached input** and **0 reasoning output** tokens. These are two snapshots of the same thread. The top-level counters come from native token-usage notifications. Each worker retains the shared driver's default `model_tokens_status` field. Billed usage, quota changes, internal provider calls and retries, and a hard token or cost limit are unknown.

## Comparison and remaining gates

The [second Execution Control trial](../execution-control/second-trial.md) used the same fixture and tracked configuration. It reported 12.683 s overall, 14.296 ms to terminal Turn, 19.770 ms to independently verified idle, a 32.798 ms resume RPC and a final cumulative counter of 32,840. Its original Controller stayed alive and retained the checkpoint digest while only the App Server restarted. This trial adds process startup, durable SQLite and Git validation, and lease reconciliation. The old 0.980 s restart-to-checkpoint measurement spans different boundaries from the current initialization, disk-recovery and resume stages. The two overall timings and token totals describe separate runs and cannot isolate Controller overhead or establish a performance advantage.

Codex owns native thread persistence and exact-ID reopening. Continuum binds the task and completion criteria to that native thread, verifies durable progress and workspace state, and fences dispatch among Controllers sharing this database. The lease does not control other native clients. The isolated fixture exercised local writes only. Forced process death, repeated live recovery, quota-driven automatic resume, external effect settlement and matched performance against native resume or Goals remain open. No overall Execution Control, Integrated Continuity, live M4 or release gate passed on this result.

[PR #28](https://github.com/ByeonDoHyeon06/continuum/pull/28) was open, mergeable and passing its offline CI at head `6f6f6a6`. It contains the separate [first failure](../execution-control/first-trial.md) and [second pass](../execution-control/second-trial.md), which were preserved. [PR #27](https://github.com/ByeonDoHyeon06/continuum/pull/27) was merged. This Controller experiment was executed on local branch `feat/controller-restart-offline`, based on PR #28, outside its CI and review scope.
