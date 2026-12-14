# Scheduled Advisory retry

The one authorized retry passed on Ubuntu with Codex CLI 0.172.0 and the existing ChatGPT sign-in. The first failure is preserved in [advisory-first.md](advisory-first.md). A synthetic checkpoint was used. The foreground check resolved the executable to an absolute path, confirmed its version under the service PATH, checked the authentication file's identity without opening it, and pinned an account witness from `account/read`. The fresh service verified the pinned executable, credential source and account before sending one `account/rateLimits/read` with `excludeResetCreditDetails=true`.

| Measurement | Result |
| --- | ---: |
| Registration to due time | 89.003 s |
| Due time to Controller entry | 1.142 s |
| systemd service start to Controller entry | 135.6 ms |
| Controller initialization and Lease claim | 14.9 ms |
| App Server initialization | 153.5 ms |
| Account identity check | 938.8 ms |
| Quota RPC | 279.2 ms |
| App Server shutdown | 14.1 ms |
| Callback user / system CPU | 131.0 / 28.2 ms |
| Callback peak RSS | 30,796 KiB |
| App Server initialization user / system CPU | 50 / 60 ms |
| App Server initialization RSS | 88,264 KiB |
| Experiment wall time | 92.938 s |

Reopening Shadow SQLite recovered the verified Advisory for both the 300-minute and 10,080-minute windows. A fresh process replaying the same callback was denied with `wake-already-claimed` and issued zero additional quota RPCs. The test units, Wake and Lease were removed, and App Server exited with code 0. Total quota RPCs were one, with zero model Turns and retries.

The provider reported ordinary usage allowed at the account level. Model applicability, provider measurement time and exact remaining tokens remain unknown. The sample did not confer execution eligibility. The synthetic setup supplies no evidence of a naturally limited task, a reset, or a Canary. [Redacted measurements](advisory-retry.json).
