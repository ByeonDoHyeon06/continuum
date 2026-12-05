# Phase A — Live Codex quota observation

**The quota read worked. The M0/M2 live gate remains open, so Phase B is blocked and Phases C and D were not run.** The existing [Phase A acceptance criteria](../../../docs/design/codex-telemetry-contract.md) and [E-M0-02 sequence](../../../docs/research/m0-feasibility.md#live-experiment-e-m0-02) governed the trial.

## Preflight

- Latest remote `main` and the checkout both pointed to [`ce01b54`](https://github.com/ByeonDoHyeon06/continuum/commit/ce01b54dbbbd2547d9a2581a6ef99418b5ad86bd), the M6.1 merge via PR #26. GitHub returned zero checks on that commit and zero Actions runs filtered to `main`. The current offline workflow runs on relevant PRs and selected feature-branch pushes. The [M6.1 PR workflow](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47578968669) passed.
- [PR #27](https://github.com/ByeonDoHyeon06/continuum/pull/27) was the only open PR. Its head `915912de07e76bc0842c72f09b34e500395c9852` passed the [offline check](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47580610479). The PR was inspected separately from the tested `main` checkout. Its [M6.2 evidence](https://github.com/ByeonDoHyeon06/continuum/blob/915912de07e76bc0842c72f09b34e500395c9852/evidence/m6/comparison.md) records two matching runs of 356 tests and 1,440 synthetic evaluations. The preregistered result is **NO-GO**. Fixed 15% reduced forced-stop cases from 135/288 to 18/288, while capped elapsed time increased 21.29% against a 5% ceiling. Near-finish cases took 12× as long as the reactive baseline, and there were 102 unnecessary-pause cases by the protocol's proxy.
- M0–M5 offline evidence covers fixtures, policy replay, checkpoint and scheduler state, fault injection, and adapter plans. The earlier [M2 quota diagnostic](../../m2/codex-telemetry.md) used a fake child because Codex was unavailable. The [M3 drain](../../m3/drain.md) and [M4 composed trials](../../m4/e2e.md) do not establish live interruption, restart, or scheduling. M6.2 supplies no actual token, quota, or quality measurements.
- The local host ran Codex CLI 0.172.0, Ubuntu 24.04.4 LTS, Linux 6.8.0-139-generic x86_64, and Python 3.12.3. `codex login status` reported ChatGPT authentication. `python3` substituted for the unavailable `python` alias. The probe inherited the installed CLI configuration and used a disposable working directory and a dedicated stdio App Server child. It received no existing thread ID and made no thread or turn request. The CLI handled authentication through its normal path. The evidence collector accessed no credentials or authentication files.

## Measurements and disposition

One explicitly invoked `account/rateLimits/read` returned at `2026-12-05T23:11:57Z` according to the local clock. The [redacted per-test measurement](quota-read.json) preserves the process timings, outcome, window durations, reset hint status and parser flags. The [App Server reference](https://learn.chatgpt.com/docs/app-server) and [v0.172.0 schema](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/app-server-protocol/schema/json/v2/GetAccountRateLimitsResponse.json) were reviewed for interpretation.

| Check | Result |
| --- | --- |
| Official quota read | Confirmed for this invocation and host. Exit 0, with one normalized bucket and two usable windows. |
| Usage and remaining precision | The returned `usedPercent` values met the integer-percent schema. The diagnostic derives remaining percentage points as `100 − usedPercent`. Provider rounding, measurement error, underlying quota units and exact available tokens remain `unknown`. |
| Multiple quota windows and reset | Observed primary 300 min (5 h) and secondary 10,080 min (7 d). Both reset hints were valid epoch seconds later than local receipt. Exact account reset values were removed from shared evidence. Whether capacity or ordinary permission recovers at the reported instant remains `unknown`. |
| Freshness | Local receipt timestamp observed. The versioned quota shape supplies no measurement timestamp or age bound. Refresh cadence, cache age and reporting lag remain `unknown`. |
| Account and model scope | The CLI reported the authentication mode. The report contains one redacted bucket ordinal. Independent account binding and an exhaustive inventory of the applicable account, model and other limiting windows remain `unknown`. The schema's optional bucket labels and model aliases do not establish that inventory. |
| Ordinary usage and other limits | The response supplied a boolean ordinary-usage field. Independent validation of its scope and behavior at reset remains `unknown`. The diagnostic flagged credit or spend-limit metadata and reset-credit metadata. Neither contributes to ordinary quota or a resume decision in this trial. |
| One-shot resource cost | **1.432 s** wall, **0.66 s** total CPU (0.31 s user, 0.35 s system), **115,328 KiB** peak RSS (about 113 MiB). Includes Python startup and App Server start, read and reap. Excludes CLI version and login status checks. GNU `time` peak RSS is a per-process/child accounting maximum on Linux. Aggregate concurrent RSS, steady-state overhead and latency variance remain `unknown` with one sample. |
| Additional inference | The existing probe sends `initialize`, `initialized` and one `account/rateLimits/read`. The official method fetches usage metadata, and the [versioned integration tests](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/app-server/tests/suite/v2/rate_limits.rs) exercise a usage endpoint. The trial initiated zero task/turn inference requests. Independent backend token or billing attribution was unavailable. |

The diagnostic reported `support=unknown`, `coverage_complete=false` and `eligible_to_resume=null`. Without independently verified scope, freshness, precision and reset/permission semantics, Continuum cannot construct a verified live `UsageSnapshot` or use this read to trigger an interruption or authorize a launch. No inference experiment, induced exhaustion, reset credit consumption or scheduler registration took place. Phase D's comparison conditions and acceptance criteria must be preregistered before any such live run, after the preceding live gates and benchmark authorization are satisfied.

## Follow-up priorities

1. **P0 — Establish the data contract.** Obtain versioned provider evidence for measurement time or a conservative age bound, quantization/error semantics, account and model binding, complete applicable window inventory, and reset/ordinary permission behavior. Use documented metadata and naturally occurring observations within an authorized scope. If the official interface cannot supply these guarantees, record a diagnostic-only capability and prepare a reviewed reactive/manual disposition. Keep live reserve and automatic resume gated.
2. **P1 — Measure ongoing observation separately.** After agreeing a bounded read-only trial, compare cold reads with a controller-owned persistent App Server and documented update events, where available. Measure idle/P95 latency, CPU, per-process and aggregate memory, and request counts. Preserve timeout and shutdown evidence before proposing a monitoring cadence.
3. **P2 — Preserve the M6.2 no-go in the later comparison.** Match workload, model, reasoning, permissions and completion criteria. Preregister the near-finish stratum, premature-pause definition and elapsed-time guard with native reactive behavior as a control. A finish exception must account for required verification and all limiting windows. The live benchmark remains gated.

## Reproduce

On Linux with Python 3.11+, GNU `time`, Git and an already signed-in Codex CLI, run from the checkout root with explicit authorization for one read. Use a new output path to retain the original evidence.

```sh
(set -C; python3 -m experiments.m0.live_quota_evidence --read-quota > evidence/live/phase-a/quota-read-repeat.json)
```

The [collector](../../../experiments/m0/live_quota_evidence.py) runs `codex --version`, `codex login status`, and `python3 -m continuum.codex_telemetry --read-quota`. It times only the diagnostic subprocess. Raw RPC messages and stderr are excluded from evidence. The collector writes only the normalized window shape and flags, omitting account identifiers, model and bucket labels, usage percentages, exact reset values, and credit data. No repeat read took place in this trial.

`python3 -m unittest discover -s tests -q` passed 354 tests on the `main` checkout with the collector and its two redaction tests. These tests exercise local and offline behavior.
