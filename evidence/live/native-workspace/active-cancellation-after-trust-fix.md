# Live active-Turn cancellation after trust initialization fix

**Passed for an active Turn interrupted before its first edit.** The [native development reattempt](second-development.md) passed, satisfying the conditional authorization. This run used a new managed checkout and a different persistent Thread. The scoped documentation request could change only the experimental native-workspace guidance. The observer issued one `cancel --task ID --confirm` when the exact managed Turn-start marker arrived. There was no repeat, extra Turn, native verification command or quota RPC.

| Measurement | Observed |
| --- | ---: |
| CLI wall time | 3.16 s |
| Cancel CLI submission through response | 132 ms |
| Native interrupt submission through terminal event | 18.740 ms |
| App Server shutdown | 24 ms |

The cancel command first reported `draining`. SQLite recorded `operator-cancel-requested`. The Controller sent one `turn/interrupt` on the owned Thread and Turn, then observed `interrupted` and verified the exact idle Thread. A fresh read of the persisted native rollout matched the Thread and Turn and contained one `turn_aborted` record with reason `interrupted`. The ordered journal was `register → start → drain → turn_ended → checkpoint → cancel`. The independently reopened checkpoint was manual-only.

Git remained clean. No native edit or command receipt occurred, and there was no unsettled work, Wake, lease or quota check. The App Server exited normally with code 0 and its owned process group was empty. This validates cancellation during an active Turn without an in-progress edit. The cases involving a partially applied file change or late tool effect remain unverified live. The original [conditional skip](active-cancellation.md) remains unchanged. [Machine-readable evidence](active-cancellation-after-trust-fix.json)
