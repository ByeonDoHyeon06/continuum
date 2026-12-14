# User timer after terminal closure

**Passed.** One user systemd calendar timer was registered from a child with its own controlling pseudoterminal. The observer closed the terminal master. The child exited on SIGHUP, and the user timer stayed active with no Controller or App Server running in the originating terminal. The callback started after the child exited and recovered the exact SQLite Wake, checkpoint and unissued synthetic Lease. It ran once.

| Measurement | Observed |
| --- | ---: |
| Registration to scheduled due time | 89.550 s |
| Confirmed terminal process exit before due | 89.495 s |
| Due time to callback entry | 1,083.630 ms |
| Controller initialization and Lease claim | 13.219 ms |
| Callback user / system CPU time | 78.917 / 14.164 ms |
| Callback peak RSS | 23,040 KiB |
| End to end | 91.034 s |

The user timer, service and timer stamp were removed, and the synthetic Wake and Lease were retired. No model Turn or quota RPC occurred. The observer did not end the host login session. Last logout, suspend and reboot remain separate experiments. [Machine-readable observations](terminal-close.json)

Run only after authorization for one test user timer.

```sh
python3 -m experiments.live.systemd_terminal_trial --confirm
```
