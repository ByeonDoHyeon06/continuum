# Live Ubuntu user-timer trial

**Pass for same-boot user systemd delivery and cleanup with synthetic tasks.** Ubuntu 24.04.4 LTS, systemd 255 and the existing unprivileged user manager registered two independent transient timer/service pairs. Total run time was **101.557 seconds**. There were zero model Turns, quota reads, App Server launches, privileged operations or host reboots.

The seed Controller wrote two captured task checkpoints and future Wakes to private SQLite, then exited. The supervisor reopened the database briefly to project the timers and closed it. It canceled one reservation in SQLite while keeping its OS timer scheduled. Between registration/cancellation and delivery, no task Controller or App Server was resident. The measurement supervisor waited for private callback reports.

A timer-triggered new Python process reopened the exact normal checkpoint, task revision and WakeTicket. It claimed exactly one durable, non-dispatching Lease with no issued command and exited. The canceled timer still triggered its own service, which returned `wake-unavailable` and left no Lease or live Wake. A manually replayed invocation of the successful service ran in another process and returned `wake-already-claimed`. The original Lease remained identical. This replay did not create a third reservation.

| Measurement | Normal reservation | Canceled reservation |
| --- | ---: | ---: |
| Configured time after registration began | 84.680 s | 99.659 s |
| Due to systemd process start, derived | 1,005.937 ms | 1,011.941 ms |
| Due to Controller callback entry | 1,084.296 ms | 1,094.317 ms |
| systemd process start to callback entry | 78.359 ms | 82.376 ms |
| Callback entry through SQLite initialization and claim decision | 14.982 ms | 6.194 ms |
| Callback process user/system CPU | 73.104 / 22.031 ms | 76.975 / 16.205 ms |
| Callback process peak RSS | 22,912 KiB | 22,912 KiB |

The systemd process start estimate subtracts measured interpreter/import startup from callback-entry delay. It uses the observed wall/monotonic relationship on the same boot. CPU and RSS cover each fresh callback process. These figures do not measure user manager overhead, standby power, suspend behavior or reboot recovery.

After delivery and replay, the driver stopped only both uniquely named test unit pairs, removed their timer stamps, verified the names were inactive and unloaded, and canceled all remaining synthetic reservations. The private database reported zero active Wakes and Leases before deletion. A post-run manager query found zero test units.

An initial fixture seed failed on a duplicated synthetic grant identifier before it registered any unit. The corrected fixture uses distinct grants. The measured run is the only run that registered OS timers. [Sanitized raw metrics](user-timer.json)

The live OS experiment covers timer delivery only with synthetic task inputs. It complements the [offline clock, reboot-witness and duplicate checks](../../../docs/design/codex-parked-wake-validation.md#ubuntu-systemd-adapter-boundary). It did not test a naturally occurring quota limit, a production scheduler installation, host suspend/reboot or inference.

The measured driver has SHA-256 `d8cd1b5ec0a3819f2c913dcc9da8ba642cfc336d6173fe01d63361528bb1001d`. A repeat requires separate authority and a new evidence output path.

```sh
python3 -m experiments.live.systemd_wake_trial run --run-approved --evidence /tmp/continuum-new-systemd-trial.json
```
