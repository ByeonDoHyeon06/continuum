# First live multi-Turn Native Runtime Pilot

**Failed the completion gate.** On Codex 0.172.0, one isolated persistent Thread ran two exact Turns under the approved ChatGPT model and default effort. It finished in 42.879 seconds. The first Turn's isolated `test_experimental_runtime.py` command ran 13 tests and returned an assertion failure. This produced the only follow-up. The second Turn's command also ran 13 tests and returned an assertion failure. The task became `blocked`. The driver retained the test count and failure classification. The names and tracebacks of the selected test failures are unknown.

An independent review reopened SQLite and the native rollout. It matched the original approval, both exact user prompts and the two terminal Turns to one Thread and one execution binding. It matched two scoped file-edit calls to their receipts. The other model tool calls listed the local tool inventory. The working tree changed only the approved source and documentation. Tests, commit, configured remotes, the registration-only dispatch and execution-grant code showed no change.

The independent status matrix ran only the extracted status function with the existing request contract and stubbed ownership and clock. The candidate refers to `RequestContract.execution_deadline`, which the contract does not define. The existing expiry is `RequestContract.expires_at`. The candidate was left in the disposable checkout and preserved as a review patch.

| State | Expected | Independent result |
| --- | --- | --- |
| Running, owner present, one Turn left | 1 | `AttributeError: execution_deadline` |
| Running, owner present, expired | 0 | `AttributeError: execution_deadline` |
| Running, owner unavailable | 0 | 0 |
| Waiting, draining, blocked | 0 each | 0 each |
| Completed, canceled | 0 each | 0 each |

SQLite recorded `start → turn_ended → pilot_turn → turn_ended → block`. The App Server exited normally in approximately 24 ms, and its process group was empty. The reopened task had no outstanding tool effects, checkpoint, Wake, Lease or quota check. No quota RPC, natural limit, interrupt or automatic retry occurred. The final native cumulative counter was 143,095 tokens (141,857 input, 1,238 output). Provider quota charges and per-Turn billing are unknown.

The experiment validates same-Thread dispatch of a second Turn after an independent failing check. It provides no successful live Pilot completion. The candidate was not applied to the product branch. [Machine-readable observations](first-pilot.json) · [Candidate patch](first-pilot-candidate.patch) · [Original experiment plan](../../../docs/design/native-continuity-pilot.md#first-live-pilot-proposal)
