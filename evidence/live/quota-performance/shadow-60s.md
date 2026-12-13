# Bounded live Shadow observation

**Shadow observation passed. Natural rollover was not observed.** Codex CLI 0.172.0 used the isolated read-only App Server and existing ChatGPT sign-in. The authorized ceiling was three quota reads and 60 seconds. The run made two successful quota RPCs, zero model Turns and zero automatic retries. It ended in 55.920 seconds and the App Server exited normally.

The first request started 1.344 seconds after App Server launch. The second started 31.604 seconds after launch, a 30.260-second request-to-request gap. No quota-change event arrived, so the second request was the planned 30-second fallback after the first reply. The remaining runtime could not accommodate the next fallback. Native emitted one account update. This run exercised suppression of early and unnecessary reads. Deduplication of synthetic events remains an offline result.

Both reads saved distinct 300-minute and 10,080-minute windows in private SQLite. A fresh process opened the same database after the App Server shut down and recovered both separate windows and the unchanged Shadow result. Both had pending reset hints and no observed rollover. Physical separation of scope and execution is reflected in the status on disk. Support is unknown, coverage remains incomplete, and resume eligibility is null. The experiment's wire permit list has no Turn or scheduling method. Actual model availability after reset was not tested.

The [redacted evidence](shadow-60s.json) omits account and meter identifiers, usage percentages, exact hints and time-to-reset values. The database used owner-only file and directory permissions; its private contents stay outside the repository. The original [Phase A](../phase-a/report.md), [cold and resident measurements](report.md) and [M6.2 comparison](../../m6/comparison.md) were preserved.

Reproduce only with separate authorization against a new private directory. The executed watcher was at `66b249b`.

```sh
shadow_state_dir=$(mktemp -d /tmp/continuum-shadow.XXXXXX)
python3 -m experiments.live.quota_watch --run-approved --state "$shadow_state_dir/shadow.db" --model-scope quota-observer --session-scope isolated-shadow-60s --seconds 60 --reads 3
```
