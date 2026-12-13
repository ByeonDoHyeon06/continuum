# Live systemd replay on a consumed Wake

**Passed, without authentication.** The earlier [scheduled read](report.md) sent one authenticated quota RPC and left its live duplicate replay unresolved. This follow-up used the revised user timer and retained transient oneshot service on the same Ubuntu user manager. It created a new synthetic reservation and consumed its exact SQLite Wake through the existing Lease before the OS delivered the callback. There was no reader configuration or auth setup.

The timer started one callback. After the process exited, the supervisor restarted the retained service with the same arguments. Both independent processes returned `wake-already-claimed` before reader setup. The original Lease was unchanged. The test removed its service, timer, persistent stamp, Wake, Lease and grant. Wall time was 8.689 seconds. Authenticated RPCs and model Turns were both zero. This verifies actual duplicate rejection after a consumed Wake in the revised service path. The original authenticated sample remains separate. [Raw redacted result](consumed-wake.json)

Reproduce on an authorized Ubuntu user manager with `python3 -m experiments.live.scheduled_quota_replay`. It creates and removes one disposable timer. It does not read Codex authentication or require a Codex binary.
