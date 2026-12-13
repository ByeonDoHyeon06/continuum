# Natural reset observation readiness

**The first authorized sampling opportunity was outside both observation bands.** The previous Shadow SQLite sample was about six minutes old at review. Its stored 5-hour hint was roughly 4 hours 48 minutes away, and its stored 7-day hint was roughly 6 days 23 hours 48 minutes away. These are approximate relative times at the local check, based on prior hints whose provider measurement age is unknown. Exact hints, usage percentages and account details are private.

The readiness check opened only the previous local Shadow database. It made zero authenticated quota requests, zero model Turns and zero scheduling changes. No before or after reset sample was taken, so natural rollover and actual model availability both remain unverified. An elapsed hint alone cannot establish either result.

For each naturally limited window, the eligible before band is 2–5 minutes prior to its current hint and the after band is 1–2 minutes after. If the limit remains, one reading about five minutes after the hint is eligible. The two-window allowance is at most six reads total, each in a separate run of at most 30 seconds, with no model Turns or retries. An expired or changed hint or missing before sample keeps that window's reset result unverified. [Run protocol and separate real scheduler authorization](../../../docs/design/codex-parked-wake-validation.md#natural-reset-observation-protocol)

## Follow-up readiness

The existing private observation was about 10 hours 18 minutes old when reviewed. Its provider measurement time, account binding and applicable-window coverage were unverified. No new authenticated read, timer registration or App Server launch occurred. Rollover, actual limit clearance and model availability therefore remain unverified separately.

The later authorization text named a post-reset read at +12 minutes and expiry at +6 minutes. The operator selected new timing and expiry conditions to be supplied separately. Do not reinterpret the numbers or install a timer for this request. The earlier timing bands remain a design example only until replaced by a valid approved schedule and suitably scoped current evidence.

## Corrected timing and one preparation read

The corrected schedule uses 2–5 minutes before, 1–2 minutes after, an optional single read around +5 minutes if the limit persists, and a +6 minute expiry. A single authorized 30-second preparation run completed in 1.406 seconds with one quota read, zero Turns and zero automatic retries. The returned native account identifier matched the previous private keyed binding. The reused model/session labels also matched locally. Those labels do not attest provider-side per-model scope.

Both observed windows were present. Neither showed full display usage or a known ordinary-use denial. The hints were approximately 4 hours 59 minutes and 6 days 4 hours 41 minutes away at the local check. Exact values and raw identifiers remain private. Provider measurement time, precision and per-model applicable inventory remain unknown. The preparation did not qualify a naturally limited window, so no observation timer was registered. Natural reset, limit clearance and model availability remain separate and unverified.
