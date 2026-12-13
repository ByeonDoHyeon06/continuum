# Scheduled read-only Shadow quota trial

**Partial.** On Ubuntu 24.04 with the user systemd manager and Codex CLI 0.172.0, one transient timer fired. An independent Controller reopened its SQLite task store, claimed the exact Wake and existing non-dispatching Lease, then started an isolated App Server. The callback sent exactly one quota RPC with `excludeResetCreditDetails=true` using existing ChatGPT authentication. It ran zero model Turns and made zero automatic retries. The Controller that seeded the reservation had exited. A measurement process stayed alive without an App Server or an open Controller store until delivery.

The callback matched the account against an earlier keyed scope and saved the response to a private Shadow database. An independent reopen verified both the 300- and 10,080-minute windows, the same local scope, and no execution eligibility. The native App Server exited normally. Teardown removed the timer, service and stamp and retired the experimental Wake, Lease and grant. The private Shadow snapshot remains. Account details, individual usage, exact reset hints and raw protocol replies are omitted.

| Measurement | Observed |
| --- | ---: |
| Registration to due | 84.452 s |
| Due to Controller callback entry | 1.129 s |
| Local Controller callback entry through SQLite/Lease claim | 14.014 ms |
| App Server spawn through initialization | 0.163 s |
| ChatGPT authentication route check | 1.184 s |
| Quota RPC round trip | 0.432 s |
| App Server shutdown | 0.014 s |
| Entire callback, excluding interpreter startup | 1.822 s |
| Controller user and system CPU | 0.123 s + 0.030 s |
| Controller peak RSS | 28.6 MiB |
| App Server user and system CPU through the reply | 0.130 s + 0.110 s |
| App Server peak RSS through the reply | 100.5 MiB |
| Supervisor wall time including parked interval and teardown | 87.919 s |

The initial driver read a missing systemd `ExecMainStartTimestampMonotonic` as zero. The resulting `systemd_exec_to_controller_entry_ms` in [first.json](first.json) is invalid. The same-boot journal records about 123 ms from systemd's **Starting** message to callback entry. Actual process-start-to-entry latency remains unknown.

## Replay and restarts

The manual replay command failed before the second callback ran, with `CalledProcessError`. The unit journal recorded one successful start and exit. At replay there was no affirmative verification of a retained service definition, and the first driver did not preserve a sanitized command error. The exact rejection reason is unknown. The runtime totals therefore contain one real read and zero *executed* replay callbacks. Duplicate rejection in the live scheduled reader remains unverified. The successful earlier synthetic timer replay is separate evidence.

The revised driver retains the transient definition with `--remain-after-exit` while the main process is gone and replays it with an explicit restart after checking the exited state. Exact callback code is also tested offline against an already claimed Wake, with a stub observer. The second invocation returns before reading its reader configuration. The revised systemd replay has yet to run live. No second timer or authenticated read was attempted under this approval. This trial established no natural limit, reset, limit clearance or model availability.

## Reproduction

The command requires separate approval for a new authenticated timer and an owner-only Shadow database whose account binding and labels were previously verified. Supply a new destination inside an owner-only directory and a new evidence path.

```sh
python3 -m experiments.live.scheduled_quota_trial run --run-approved \
  --shadow-source /private/earlier/shadow.db --shadow /private/trial/shadow.db \
  --model-scope SAME_LOCAL_LABEL --session-scope SAME_LOCAL_LABEL \
  --evidence evidence/live/scheduled-quota/next.json
```

For offline coverage without an authenticated account or user timer, use `python3 -m unittest discover -s tests -p test_systemd_wake.py`. The prior baseline uses separate [synthetic systemd evidence](../systemd/user-timer.md) and [cold and resident measurements](../quota-performance/report.md).
