# One-shot account Advisory trial

**Passed for account-level observation.** The isolated Codex 0.172.0 App Server exposed independent ChatGPT routing metadata through `account/read`. That routing account matched the single `account/rateLimits/read` reply. The private Shadow database was reopened and both 5-hour and 7-day window durations were present. The response's `ordinaryUsageAllowed` value was true. Real denial persistence was not exercised by this response. Separate offline fixtures cover explicit false and a subsequent unknown permission.

The quota RPC took about 240 ms and total wall time was about 1.626 s. The App Server exited normally. One quota request, zero model Turns, zero retries, and zero scheduler registrations occurred. Account identifiers, exact usage percentages and reset times remain private. Model applicability, provider measurement time and exact remaining tokens are unknown. Executable eligibility stayed unset. [Measurements](account-advisory.json)

The reproducer requires a separately authorized run.

```sh
python3 -m experiments.live.account_advisory_trial --run-approved
```
