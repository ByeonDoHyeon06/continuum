# Native continuity pilot

## Read-only wake

A Native Runtime that verifies the exact terminal `usageLimitExceeded`, idle Thread and settled tool inventory keeps the existing manual checkpoint. A separate, bounded grant may schedule one post-reset account read for that checkpoint. Bind the grant to the checkpoint, original request and binding, exact Thread/model/account mapping, the applicable Shadow windows, current authority and a clock witness. A natural limit or an elapsed hint alone grants no read. A separate later model grant cannot widen this one.

Use an experimental task's existing SQLite Wake slot and Lease in a separate **observation-only projection**. This projection cannot yield an executable resume ticket. A read grant has its own expiry, independent of the elapsed foreground execution deadline. A matching same-boot callback must be due, still authorized and unclaimed. It consumes the allowance durably before reading. A later cancellation ends pending authority, and a consumed read cannot be retried even if its result is lost. The verification path opens no inference-capable transport. A fresh reply goes only to the existing Shadow state, which continues to report unknown executable eligibility.

Use a terminal denied, account-bound Shadow sample and verified applicable windows. For the prototype, schedule at the latest reset hint of the known full windows plus 60 seconds, before the approved expiry and within six minutes of the hint. Both supported periods are tracked independently. Incomplete scope, stale local receipt at enrollment, unknown reset, changed account/model/Thread, changed authority or clock discontinuity blocks the read. Local receipt time is not provider measurement time.

The pinned protocol can return `workspaceRouting.chatgptAccountId` in account metadata and `accountId` in the quota response, but their applicability to a specific model/window across a stopped Turn has not been established by live evidence. The current foreground binding also uses local authentication provenance and cannot attest that mapping. The implementation therefore admits only the explicit offline fixture witness. Native production keeps a manual checkpoint without a reservation when scope is unknown. No real registration or authenticated read is part of this change.

## Practical Pilot

Select a real, reviewable development task that already has an independently checkable completion condition and no external effects. The existing one-Turn scope makes complex investigation and feedback impractical, and a fixed file allowlist and one test file can exclude valid refactors. Start with a bounded workspace scope and named, reproducible check chosen by the operator. Keep external/network effects, approval escalation, automatic commit and push out of the first Pilot. Broaden paths only through an explicit new grant.

Propose multiple native Turns on one owned persistent Thread under one request and unchanged completion checks. The operator sets a maximum Turn count, wall budget and permission scope at start. Start each additional Turn only on the same idle Thread after reconciling the previous Turn's inventory. A failed independent check can justify a bounded follow-up carrying its result and the original unmet criterion. Stop when the checks pass, scope changes, receipts are missing, or the budget expires. Status should show verified file changes, unsettled effects, remaining completion conditions, expiration and the next scheduled read if one is authorized. Manual recovery and cancellation use the same checkpoint and exact Thread binding.

For the first practical Pilot, choose one pending repository issue with a reproducible local check. Consider two native Turns, with the second reserved for an unmet criterion, and select the exact workspace, allowed paths, deadline and test command with the operator. Record normal completion if no natural limit occurs. If a natural limit occurs, preserve the verified checkpoint and measure the observation path only where account and window scope are established and a read is authorized. A separately approved later Canary can test completion from that checkpoint. Multi-Turn inference, extended execution and authenticated reset observation require their own approved experiments.

## Host lifecycle

| Condition | Behaviour and verification boundary |
| --- | --- |
| Closing the originating terminal | A separately installed user timer/service runs under the user manager rather than the terminal scope. The foreground model Controller can still stop with its terminal. The earlier disposable timer experiment verified fresh callback delivery without a resident Controller. |
| Last logout | The user manager may shut down after the configured delay without linger. On this Ubuntu host, systemd 255 reported a running user manager and `Linger=yes`. No logout trial was run. |
| Controller exit or restart | Persisted Wakes can be reprojected, with no dependency on in-memory grants. A lost response after allowance consumption never permits an automatic reread. |
| Suspend | Wall-clock timers generally trigger after resume if an elapse was missed. The callback still compares wall and suspend-aware boot clocks and checks the expiry. No wake-from-sleep privilege is requested. |
| Reboot | A transient unit is not durable installation. A user manager that starts and reloads enabled on-disk units can catch a missed calendar elapse with `Persistent=true`. Continuum refuses an old boot witness. It needs explicit host revalidation, current scope and authority before any new projection. |
| Missed reset window | Reconcile the current SQLite ticket against the unit inventory. Same-boot delivery still within the grant can observe once. Retire expired/revoked tickets and remove stale unit projections. No catch-up run beyond the deadline. |

[systemd.timer](https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html) · [loginctl](https://www.freedesktop.org/software/systemd/man/latest/loginctl.html) · [logind.conf](https://www.freedesktop.org/software/systemd/man/latest/logind.conf.html)

## Possible later Canary

Record any proposed execution consent separately from observation. Upfront consent can fix the original request, criteria, workspace, effective model, permission ceiling, maximum one Turn and a hard expiry. Bind it to the actual Thread and checkpoint only after the exact owned Turn has stopped and its workspace and tool inventory have been verified. A delayed worker could then check both bindings without an interactive user. It would still need current authority, evidence of account/model scope, a fresh post-hint read and the separately approved provider admission policy. A known denial blocks the attempt. Under an approved Canary policy, the provider's acceptance of the actual remaining Turn would establish availability for that attempt only.

Revoke on operator cancel or drift. Reserve the single attempt before submission and reconcile an uncertain reply without replay. The [existing offline Canary](codex-reactive-mvp.md#offline-canary-rehearsal) models this fence. A stored grant or successful Shadow read carries no executable permission. Current provider semantics that are unverified remain unknown and the automatic gate stays closed.
