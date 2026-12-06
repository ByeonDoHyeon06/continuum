# Offline controller restart validation

[PR #28](https://github.com/ByeonDoHyeon06/continuum/pull/28) is ready for review. Its original [first failure](../execution-control/first-trial.md) and [second pass](../execution-control/second-trial.md) remain intact. The pass covers one injected stop and resume while the same controller remained alive.

The [restart worker](../../../experiments/live/controller_restart.py) reopens durable Continuum state in a fresh process. It uses the existing SQLite task and checkpoint journal, Git workspace manifest, pull scheduler, lease and reconciliation, with the Codex App Server request planner and the execution-settings parser used in the previous trial. The wire fixture writes only local dispatch evidence. It performs no authenticated provider operations.

| Offline case | Observation |
| --- | --- |
| Checkpoint and fresh processes | The checkpointing process was killed after persistence. A separate process reopened its database and dispatched exactly one fixture continuation. Across a two-pause test, distinct checkpoints and leases carried the same thread and contract to completion. |
| Concurrent and stale ownership | The second controller attempted to recover while the first held the database lock across issuance and dispatch. It could not dispatch. The old ticket remained stale after successful continuation. |
| Lost response and process death | A lost start receipt blocked the issued attempt. Separate kills after durable issue and after writing the fixture dispatch each left an unresolved attempt. A new process did not resend either command. |
| Workspace and settings | Changed Git workspace bytes, execution settings or profile bytes closed admission. A native response showing an active thread and a pause attributed to an unrelated turn also closed admission. |
| Checkpoint corruption | Altered and missing checkpoint rows refused recovery before any fixture command was written. |
| Criteria | The final original artifact and reply criteria were independently checked. A `DONE` reply with incorrect file bytes did not complete the task. |

[Raw fault test results](fault-tests.txt) cover 13 tests. The [unsigned installed-binary preflight](unsigned-native-preflight.json) is separate. Codex 0.172.0 ran in empty test homes with a network namespace, zero model turns and synthetic injected history. It confirmed exact-ID native metadata reopening and reproduction of the default workspace-root change. It did not exercise the controller's new SQLite dispatch path with an authenticated App Server.

Reproduce with `python3 -m unittest discover -s tests -p test_controller_restart.py -v` and `python3 -m experiments.live.execution_binding_preflight`. The [trial and comparison design](../../../docs/design/controller-restart-trial.md) defines the next authorized-scope proposal, expected fault outcomes and native comparators. The offline result leaves actual controller-and-App-Server restart recovery, quota-driven automatic resume, native relative performance and release gates open.
