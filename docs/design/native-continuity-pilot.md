# Native continuity pilot

## Read-only wake

A Native Runtime that verifies the exact terminal `usageLimitExceeded`, idle Thread and settled tool inventory keeps the existing manual checkpoint. A separate, bounded grant may schedule one post-reset account read for that checkpoint. Bind the grant to the checkpoint, original request and binding, exact Thread/model/account mapping, the applicable Shadow windows, current authority and a clock witness. A natural limit or an elapsed hint alone grants no read. A separate later model grant cannot widen this one.

Use an experimental task's existing SQLite Wake slot and Lease in a separate **observation-only projection**. This projection cannot yield an executable resume ticket. A read grant has its own expiry, independent of the elapsed foreground execution deadline. A matching same-boot callback must be due, still authorized and unclaimed. It consumes the allowance durably before reading. A later cancellation ends pending authority, and a consumed read cannot be retried even if its result is lost. The verification path opens no inference-capable transport. A fresh reply goes only to the existing Shadow state, which continues to report unknown executable eligibility.

Use a terminal denied, account-bound Shadow sample and verified applicable windows. For the prototype, schedule at the latest reset hint of the known full windows plus 60 seconds, before the approved expiry and within six minutes of the hint. Both supported periods are tracked independently. Incomplete scope, stale local receipt at enrollment, unknown reset, changed account/model/Thread, changed authority or clock discontinuity blocks the read. Local receipt time is not provider measurement time.

The pinned protocol can return `workspaceRouting.chatgptAccountId` in account metadata and `accountId` in the quota response, but their applicability to a specific model/window across a stopped Turn has not been established by live evidence. The current foreground binding also uses local authentication provenance and cannot attest that mapping. The implementation therefore admits only the explicit offline fixture witness. Native production keeps a manual checkpoint without a reservation when scope is unknown. No real registration or authenticated read is part of this change.

## Practical Pilot

Use the existing `run-native` approval preview for one persistent Thread, one original request and a fixed independent verifier. `--max-turns 2 --seconds 300` opts into the bounded Pilot. An exact settled terminal history and Git snapshot are required after every Turn. The second Turn must have a specific unmet verifier criterion. Persist its admission in the task journal before submission under the same request grant and foreground Controller ownership. Include the original request and the unmet criterion in the follow-up. Recheck history, workspace, model, account and effective permissions before submission. A lost response cannot be retried. The foreground budget does not authorize a new process to continue a stopped Pilot.

Missing approved changes or required text and a structured unittest assertion failure qualify for a follow-up. Timeouts, malformed or insufficient test receipts, unsettled effects and changed settings block. A verified natural denial takes the existing manual checkpoint path. A cancel between Turns prevents another dispatch and preserves the last verified workspace. Model completion messages carry no completion authority.

### First live Pilot proposal

Expose `foreground_turns_remaining` in Experimental Runtime status so operators can see whether the running Controller has any approved foreground Turns left. Propose zero for waiting, draining, blocked, owner-unavailable and terminal tasks. For an active owned foreground task, report the remaining approved Turn count, and return zero after its deadline. Keep operator-registration output and authorization logic intact. The field is informational. Edit only `experiments/live/experimental_runtime.py` and `docs/design/codex-native-workspace.md` in a disposable checkout.

Propose one owned persistent Thread, at most two submitted Turns in 300 seconds and at most one interrupt for explicit cancellation. A second Turn is conditional on an unmet check. Use the operator's approved installed Codex, existing ChatGPT authentication, model and effort. Require `foreground_turns_remaining` in both approved files. Run the unchanged `tests/test_experimental_runtime.py` selector in the approved read-only profile at most once per verified Turn, with each command capped at 15 seconds and at least 13 tests. Review the diff and apply an operator-owned state matrix to the edited status function before calling the work accepted. Check an active owner with one of two Turns used, that same task after expiry and after owner loss, waiting and terminal states, and unchanged registration output. Allow zero quota RPCs, automatic retries, network tools, commits, pushes, service changes and quota inducement.

Record normal completion if there is no natural limit. If a natural limit occurs, keep the verified manual checkpoint and leave reset observation or Canary to a later authorization. Budget exhaustion, drift or an uncertain outcome ends the run. This proposal grants no live execution.

### Workspace and tools

| Current Pilot limit | Impact and next expansion |
| --- | --- |
| Each edited file is named and checked | Reviewable for one issue. Refactors often discover additional files during implementation. After evidence, test a bounded approved subtree with a read-only diff policy and explicit reapproval for out-of-scope changes. |
| One named unittest selector | Keeps verification reproducible but excludes other build and test workflows. Keep the verifier outside the editable paths. A later isolated trial can cover a short operator-defined list with individual timeouts, immutable entrypoints and observable exit receipts. |
| No model shell | Requires the Controller to run checks and prevents routine investigation through shell commands. A later trial may admit narrowly scoped Codex-native local commands with observable completion and independently verified sandbox restrictions. Unsettled commands still block continuation. |

Retain explicit authority, least privilege, isolated workspace, immutable original criteria, same-Thread identity, bounded cost and time, cancellation fences, durable verified checkpoints, independent completion checks, and containment of unknown effects. Delegate model interaction, native edits, sandboxing, Turn lifecycle and future command execution to Codex. Continuum owns the operator grant, history and effect reconciliation, SQLite ownership and ordering, scheduler projection, independent completion verification, and the decision to stop. Network work, external effects, commits and pushes stay outside the current grant.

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

### Separate host trials

Use a disposable SQLite fixture and test-only user service in each trial. Allow one scheduled synthetic callback, one controlled replay and explicit cleanup. Collect the expected and actual delivery offsets, boot continuity, receipt count, lease count and unit inventory. Require zero quota RPCs and Turns throughout. Keep existing `Linger=yes` and user-level units.

| Trial | Procedure and acceptance |
| --- | --- |
| Close the originating terminal | Launch a disposable terminal session, schedule from it, close it while no Controller or App Server is running, and inspect from a second session. Confirm exactly one consumed Wake and removal of the test units. |
| Last logout | Use a disposable session on the approved host, log out of the final session for that user, then inspect after login. Verify journal timestamps show delivery while logged out and that replay produces zero new work. |
| Suspend across the elapse | Arrange one due time during approved suspend. Resume inside the read window and verify eligibility with a same-boot witness. Separately measure a callback delivered after expiry and require zero reads. |
| Reboot across the elapse | Use a durable test unit and `Persistent=true` on an approved test host. Verify catch-up delivery refuses the old boot witness, leaves SQLite authoritative, and requires explicit current-boot revalidation before any eligible reprojection. A missed window past expiry is retired. |

Actual logout, suspend and reboot exercises need a separately authorized host and time. The plan does not require changing linger or a system-wide setting.

## Advisory observation and a possible later Canary

In Codex 0.172.0, `account/rateLimits/read` exposes account-scoped ordinary usage permission when available, integer usage percentages and optional reset hints. A local receipt establishes when Continuum received the reply. The provider's measurement time, precision, exact remaining tokens and model-to-meter mapping remain unknown. A less-than-full display or elapsed hint alone cannot satisfy model admission. `ordinaryUsageAllowed=false` is an account-level denial signal and must block a candidate Turn. An absent value remains unknown. [Pinned account protocol](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/app-server-protocol/src/protocol/v2/account.rs#L780-L875) · [Telemetry source review](../research/codex-0.172.0-telemetry.md)

| Authority | Proposed scope |
| --- | --- |
| Read-only account observation | An explicit, expiring read grant can report account-level windows and categorical rollover clues when the authenticated account and response account are verified to match. Model applicability may remain unknown for this advisory purpose. Expose account verification, local receipt, any explicit account denial, and `model_applicability=unknown`. Keep the advisory record out of executable eligibility. A missing or mismatched account and missing grant still block. |
| One-shot task consent | A separately approved preview may bind a consent clause to request, completion criteria, workspace, account, model/effort, permission ceiling, expiry, and at most one remaining Turn. After a verified natural limit, attach the exact owned Thread, terminal Turn and checkpoint digest without widening that consent. Validate the persisted authorization without live operator input, and revoke it on cancellation or drift. |
| Provider admission | A uniquely acknowledged request and exact owned Turn subsequently observed as started supply evidence about that Turn. Inspect its terminal outcome because an initial acknowledgement can precede a usage-limit denial. The acceptance cannot certify quota precision, a future Turn or another model. |

The proposed advisory rule would remove model applicability as a precondition only for account-level read permission after account verification. The existing checkpoint-linked live Wake and release gates stay intact. A future approved Canary would require a verified natural limit and checkpoint, the same authorized binding, elapsed reset hint, a newly received matching account snapshot without explicit denial, and the single execution grant. Even then, an absent permission or unknown model-to-meter mapping would remain risk accepted only by a separately approved Canary policy. Reserve that attempt before submission. A refusal, lost response or unexpected effect closes the grant and requires manual reconciliation without replay. [Existing offline Canary](codex-reactive-mvp.md#offline-canary-rehearsal)
