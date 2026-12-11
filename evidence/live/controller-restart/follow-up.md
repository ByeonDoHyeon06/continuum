# Live Controller recovery follow-ups

The fixed [trial design](../../../docs/design/controller-restart-trial.md#authorized-crash-and-repeated-recovery-follow-ups) specifies the success conditions. Both arms ran on Codex CLI 0.172.0 with the same isolated ChatGPT authentication path and read-only native profile. Each allowance was one independent persistent thread, a 180-second cap and zero automatic retries. Only the Controller's fixture tool wrote to the private workspace. The test signal remained independent of quota. No native Goals, user Thread or operating-system scheduler participated.

The executed driver is commit `38df6d76139b0102a504358c58519d270c5b0934` with SHA-256 `a48c15051f5ab773ef67a210af4d75eefc1b64961863d35e3a1eb1fe6c438661`. Direct offline discovery passed 387 tests before the trials. Reproduction requires fresh authorization and unused output paths.

```sh
python3 -m experiments.live.controller_restart_live --run-approved --scenario crash --evidence /tmp/controller-crash-new.json
python3 -m experiments.live.controller_restart_live --run-approved --scenario repeat --evidence /tmp/controller-repeat-new.json
```

## A. Controller SIGKILL after checkpoint

**PASS.** The Controller observed A's settled write, the matching terminal interrupt, idle history and a quiet interval. It committed and reread the SQLite checkpoint. It wrote sanitized measurements and executed SIGKILL from inside the App Server context before graceful Controller cleanup. Its exit code was `-9`. The supervisor adopted and reaped the owned App Server with exit code 0 after its stdin closed. It launched the replacement only after both exited.

The replacement verified durable task, exact native Thread, original request and settings, operation receipts and the workspace. The exact wake issued one command under a Lease and Reconciliation. B committed once, the final reply was `DONE`, and the independent file and receipt checks passed. The final task was `completed` with zero active wakes, leases, duplicates or unsettled fixture effects.

| Measure | Result |
| --- | ---: |
| Whole run | 13.063 s |
| Interrupt to terminal / verified idle | 14.121 / 19.939 ms |
| Checkpoint capture, commit and verification | 46.176 ms |
| Checkpoint to Controller exit / process-group exit | 45.163 / 45.249 ms |
| Replacement initialization / durable verification | 108.337 / 41.528 ms |
| Exact-ID resume RPC / binding and history verified | 35.620 / 36.069 ms |
| Resume admission / reconciled launch | 47.679 / 96.583 ms |
| Turns / interrupts / retries | 2 / 1 / 0 |
| Observed cumulative tokens after each Turn | 21,649 / 43,669 |

[Sanitized raw measurements](crash-live.json).

## B. Two cooperative recoveries in one request

**PASS.** The one A–B–C request stopped at both declared barriers. The first two Turns ended `interrupted` with verified idle, then each wrote a checked checkpoint. Each new Controller opened the original Thread from disk under the next wake and Lease. The second checkpoint included the original A and the new B. The native history prefix and preceding manifest matched at both reopens, and all 13 settings fields matched. The third Turn completed C and returned `DONE`. The independent check found exactly A, B and C with one write and one receipt each. The final task was `completed` with zero active wakes, leases, duplicates or unsettled fixture effects. All three Continuum processes and their App Servers exited normally.

| Measure | Result |
| --- | ---: |
| Whole run | 20.602 s |
| First / second interrupt to terminal | 14.283 / 13.947 ms |
| First / second checkpoint capture, commit and verification | 42.056 / 83.644 ms |
| First / second replacement Controller initialization | 106.360 / 104.556 ms |
| First / second durable verification | 43.930 / 42.003 ms |
| First / second exact-ID resume RPC | 33.547 / 35.250 ms |
| First / second admission to reconciled launch | 93.252 / 99.499 ms |
| Turns / interrupts / retries | 3 / 2 / 0 |
| Observed cumulative tokens after each Turn | 21,701 / 32,717 / 55,163 |

[Sanitized raw measurements](repeat-live.json).

## Test count and review scope

The archived 386-test merge tree includes PR #27's four `M6ComparisonTests` cases from main and 13 offline Controller tests. The prior 385-test Controller branch was stacked directly on PR #28 and lacked those four main cases, while adding three live-path fixture tests. The arithmetic is 386 − 4 + 3 = 385. The missing cases are `test_manual_delay_only_after_forced_stop`, `test_manual_wait_advances_wall_clock`, `test_matched_summary_and_invariants` and `test_numeric_screen_rejects_incomplete_fast_case`. They are intact on main. This follow-up adds two tests, one for the second checkpoint and lease path and one for real local subprocess cleanup without a Codex launch. The [PR #28](https://github.com/ByeonDoHyeon06/continuum/pull/28) merge preview on current main passed 373 tests. The historical merge tree reproduced 386 passing tests, and the current Controller merge preview on main passed 391.

PR #28 covers the Phase A observation, gate design, and two earlier Execution Control trials. The [failed first trial](../execution-control/first-trial.md), [passing second trial](../execution-control/second-trial.md) and [first graceful Controller trial](first-live.md) retain their original evidence. The separate Controller pull request uses the head branch of PR #28 as its base so its diff contains only Controller work.

## Applicability

The token totals are native snapshots. Actual billed tokens and quota changes remain unknown. These experiments verify an abrupt Controller death **after safe stop and durable commit**, and two graceful recoveries of one request with fixture-controlled local writes. Active-Turn process death, host restart, external effects, lost provider responses in the live path, natural quota recovery, autonomous scheduling and superiority to the strongest native option remain unverified. The tested execution paths do not promote the combined Execution Control, Integrated Continuity, M4 live or release gates. The [integration and native comparison plan](../../../docs/design/codex-integrated-validation-plan.md) defines follow-up evidence and authorization.
