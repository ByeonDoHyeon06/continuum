# Second live native development attempt

**Passed.** After the [trust initialization fix](trust-initialization.md) passed offline regression and the unsigned App Server check, one authenticated reattempt was made on Ubuntu 24.04.4 and Codex 0.172.0. The independent checkout held PR #36 head `c06e26bcb864bfaf30f2d1e122d285981f0f4188`. The launcher used the local trust fix and its offline regressions, with combined launcher/test diff SHA-256 `909363e3f9f29ecc763b1342041f74de157326eac57ae9231b9385f0a1a27221`. The preview required the [original request](first-development-request.txt), the same two files, one Thread, one Turn, one named test command and a 120-second deadline. It displayed the exact disposable checkout and its single trust entry. The run used the existing ChatGPT authentication and the approved `gpt-6.2-sol` with no effort override.

| Measurement | Observed |
| --- | ---: |
| CLI wall time | 18.75 s |
| Final profile pinned, from Controller entry | 1.268 s |
| Turn-start event to terminal event | 14.309 s |
| App Server shutdown | 31 ms |
| Model Turns / named test commands / tests passed | 1 / 1 / 14 |
| Native token counters | 48,185 input, 550 output |
| Automatic retries / quota RPCs | 0 / 0 |

The named test command used its approved 15-second cap. No natural usage limit was observed. Native token counters do not establish actual quota consumption or all provider-internal activity. [Machine-readable evidence](second-development.json)

## Independent acceptance

- Reopened SQLite and matched its original request and required criteria against the approval preview. Compared the native rollout's exact Thread and terminal Turn IDs to the private recovery output. The native user message matched the original request and the approved committed file context. The stored model and unset effort matched the approved values.
- A single completed native file-change receipt covered the two approved paths. The checkout remained at the approved commit, with exactly those two unstaged modifications and no configured remote.
- The independent Python syntax-tree comparison found only one source addition, the `manual_recovery_required` boolean in Experimental Runtime status. Evaluating the reviewed expression against every state produced true only for `waiting` and `blocked`. Registration output and execution authority were outside the change.
- Removing the new regression yielded an identical syntax tree for the prior test module. The added test checks CLI output for both true states and normal completion as false, with explicit assertions on the status and boolean. No additional named test command was run during the review.
- App Server exited normally with code 0. The owned process group was empty. No unsettled native operation, Wake, lease, quota check or checkpoint remained after normal completion.

The candidate changes are preserved in [the inspected patch](manual-recovery-required.patch) and in the separate managed checkout. They were not applied to the source checkout, committed or pushed. The early [first-attempt rejection](first-development.md) remains separate. The follow-up live cancellation is documented separately. Default test settings and a clearer distinction between candidate task IDs and registered IDs remain usability candidates.
