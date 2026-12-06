# M2.7c — Codex read-only telemetry diagnostic

Status: mock transport and parser tested. One live diagnostic read succeeded on Codex CLI 0.172.0. The live gate remains open and the diagnostic has no execution or learning authority.

## Protocol and source

The public Codex [GetAccountRateLimitsResponse schema](https://github.com/openai/codex/blob/main/codex-rs/app-server-protocol/schema/json/v2/GetAccountRateLimitsResponse.json) and [rate limit integration tests](https://github.com/openai/codex/blob/main/codex-rs/app-server/tests/suite/v2/rate_limits.rs) were reviewed on 2026-12-05. They describe a legacy rateLimits view, optional rateLimitsByLimitId map, integer usedPercent, optional reset/duration, and ordinaryUsageAllowed, whose absence is not permission to infer recovery. This is documented protocol evidence, not confirmation of any installed version or account.

The Python standard-library probe is a separate, explicitly invoked one-shot diagnostic. It starts its own Codex App Server child using stdio, sends initialize, initialized and one account/rateLimits/read request, then terminates and reaps its own child. POSIX only; no shell, login, account switching, thread/turn requests, model inference, retry loop or scheduler. The read loop has a monotonic deadline (10 seconds by default, at most 30), a 1 MiB response limit, strict response IDs, duplicate-key/invalid JSON rejection and no server-request handling. Child stderr and raw errors/payloads are not printed. This is not a production supervisor: subprocess startup/cleanup and descendant containment have not been measured or hardened.

## Interpretation

- Inspect up to 32 entries in the multi-bucket map plus the legacy view. Deduplicate legacy only when its explicit limitId matches an identical map entry. Otherwise retain it separately and flag uncertainty. Bucket labels are redacted, per-report ordinals, not durable quota identifiers or a model-to-bucket mapping.
- Report remaining percentage points (100 minus integer usedPercent), capacity 100, reported reset epoch and duration if valid. Reject bools, fractional and out-of-range values for the reviewed schema. Null/invalid and elapsed reset hints are flagged; no inferred replenishment. No percentage-to-token conversion.
- Received time is a local wall-clock receipt timestamp, not a provider measurement timestamp. measured_at and error are null. Integer display granularity does not establish a provider error bound. Account identity binding, complete applicable-window inventory and freshness are unverified.
- Report ordinary usage permission as true/false/null, but never promote it to execution eligibility. Spend control, credits, reset credits, reached-type indicators and unfamiliar fields are flagged rather than silently converted into usable quota. No balance, account ID, plan, model alias, raw bucket ID or raw error text is printed. Usage and timing values remain private local diagnostic data.
- All reports have support=unknown, coverage_complete=false and eligible_to_resume=null, including a successful read. This diagnostic intentionally cannot construct an executable UsageSnapshot because the measurement timestamp, precision and scope are not established. No baseline, eligibility, shadow or learning-store wiring.

## Authorized host procedure

On a signed-in POSIX host that the operator explicitly authorizes for one read (do not run in CI, do not access credentials directly):

    codex --version
    python -m continuum.codex_telemetry --read-quota

No flag: exit 2, no executable lookup or invocation. Missing binary: exit 3, blocked report. Read failure: exit 4, sanitized blocked report. Empty usable window list: exit 5. Exit 0 means diagnostic response only, not verified eligibility. Keep the report local; share only redacted evidence with account and actual usage/reset values removed. Do not sign in, buy credits, reset a limit or start a turn as part of this experiment.

Live gate requires an explicitly authorized installed version/auth context, independent applicable-window and account/model binding evidence, measurement timestamp/freshness and precision semantics, reset and ordinary-usage permission validation, and bounded resource measurement. Do not induce exhaustion to obtain evidence. A successful one-shot read alone cannot establish those semantics. See [Phase A live evidence](../../evidence/live/phase-a/report.md) for the observed windows, resource sample and remaining E-M0-02/M2 blockers, and [offline evidence](../../evidence/m2/codex-telemetry.md) for the original mock verification.
