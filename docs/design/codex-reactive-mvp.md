# Codex-only reactive MVP proposal

## Policy

Use a Controller-owned Codex Thread and a pinned adapter. Native Codex owns the model choice, thread persistence and execution. Classify a stop as usage-limited only when the exact Thread and Turn have the structured `codexErrorInfo=usageLimitExceeded`, there is no pending native retry, and native status or recovered history confirms a terminal failed Turn. If `willRetry` is true, follow the existing Turn until terminal. A raw 429, timeout, context overflow, generic transport failure, cancellation or free-text error is insufficient. Correlate notifications with `turn/completed` and the final persisted Turn before handling a limit. [Codex App Server errors](https://learn.chatgpt.com/docs/app-server#errors)

1. Close managed admission and reconcile every pending item, approval, command, tool receipt and workspace effect against native history and an independent observable result. A terminal error only establishes Turn status. Leave unknown external effects, unsettled processes or missing history blocked and visible to the operator. Preserve unfinished work. The first scope is deterministic, checkpointable local work with receipts and a verified Git manifest.
2. Persist the exact Thread ID, request and completion criteria, settings binding, ownership epoch, verified checkpoint and the single Wake transactionally. Close the owned App Server and Controller. Use an observed reset hint for the earliest possible reread. An elapsed hint is a wakeup signal, never permission. Keep the 5-hour and 7-day observations independent. If both are known limiting, do not try a combined continuation before the later hint. Use a finite observation budget and authorization deadline.
3. At a current due Wake, open a short-lived Controller and get one fenced read Lease. Reconcile task revision, time, host, checkpoint and current account/model/session. Separate an ordinary-use indicator from full applicability and freshness. Denied, missing, stale, ambiguous or unsupported executable quota data leaves automatic resume blocked under the current gate. A retry budget is a cap for separate metadata probes and never grants repeat inference.
4. Once formally authorized and eligible, use native `thread/read` and `thread/resume` on the exact recorded ID. Confirm original scope and no competing native owner. Transactionally consume the Wake and issue one command-bound continuation Lease. Track actual native receipt and first effect. Verify the original completion criteria independently. An ambiguous start receipt, model denial, authority drift, or unknown effect never triggers another Turn. [Codex App Server threads and turns](https://learn.chatgpt.com/docs/app-server#threads-and-turns)

## Limits of the current gate and possible canary

Pinned public usage reads expose coarse percentages and optional reset/duration hints. They leave provider sample time, quantization/error, complete per-model applicable windows and exact residual token capacity unproven. A successful read and a true ordinary-use flag do not establish permission for a particular Turn. More sampling can describe reliability and latency, but cannot manufacture fields or prove complete applicability. Until the provider exposes stronger evidence or a reviewed narrower policy is approved, the current automatic path stays closed. [Versioned telemetry review](../research/codex-0.172.0-telemetry.md) [Live validation gates](live-validation-gates.md)

A candidate alternative is one **separately approved, operator-authorized canary** for a recently naturally denied owned Thread, under a new reviewed trial criterion. Before sending it, require a correlated terminal limit error, verified effect settlement and checkpoint, exact same account/model/settings/Thread, fresh read with no known denial, elapsed matching hint, bounded scope and explicit current authority. A false ordinary-use flag, an active known limiting window or unknown ownership blocks the canary. Record missing provider sample time, precision or complete meter inventory as unknown. Those fields are not converted to allow. Require a separate policy decision before accepting this uncertainty in any operator-authorized trial.

Make the canary the single remaining-work Turn under the original contract, with harmless local effects and an independent oracle. Consume one Wake and one issued command permanently. Capture definitive provider rejection, ambiguous receipt, and an accepted Turn with confirmed work as three separate outcomes. Native acceptance is evidence about that exact Turn, not future quota, other windows, or remaining tokens. An ambiguous or refused Turn ends the experiment, with no retry or substitution. This validates an operator-authorized reactive experiment only. Establishing an alternate *automatic* gate would require separate policy approval, matching live evidence and explicit opt-in. The existing M2 and M4 live criteria remain open.

## Scheduled natural reset observation

This is an independent read-only experiment proposal. It needs approval for actual timer registration and starts only with a current credible hint and a naturally used account. Use the same private Shadow state across one-shot reads. Persist an opaque run envelope with distinct readings, expiry and a shared cap. No operation alters normal account usage.

| Phase per window | Eligible time relative to its hint |
| --- | --- |
| Before | −5 to −2 minutes |
| After | +1 to +2 minutes |
| Optional after continued denial | +4 to +6 minutes |
| Expiry | +6 minutes, or immediately on account/scope drift or cancellation |

At most three one-shot reads per window and six total across both windows, with shared reads where bands overlap. A read arriving late outside its approved band is skipped. An expired, stale, canceled or duplicate callback cannot consume a second read or reschedule itself. Each process gets 30 seconds maximum including startup, read and cleanup. Zero Turns and automatic retries. At each observation, start the isolated App Server, read through the passive detail-excluded shape, record SQLite evidence, then reap it and the reader. A recognized rollover is a matched before/after comparison with newer reset hint and lower displayed usage. Continued displayed denial, ordinary permission and actual model admission are separate outcomes. If no eligible before/after pair occurs, preserve the evidence gap.

Prior cold detail-excluded samples had a 1.139 s median to reply, about 0.244 CPU seconds per cold App Server and about 100 MiB RSS while active. Six reads suggest about 6.8 s to reply and 1.5 CPU seconds in comparable conditions, excluding supervisor and timer overhead. These are estimates, not run bounds. The hard cumulative process budget is 180 seconds spread over the two windows. Keep at most one reader active at a time. No Controller or App Server stays resident during either wait. Natural reset observation does not gate independent scheduler, checkpoint or failure-closed tests. [Measured read costs](../../evidence/live/quota-performance/report.md)

## Completion criteria

| Required for a usable Codex-only MVP | Evidence still needed |
| --- | --- |
| Operator opt-in with explicit duration and attempt bounds, status, cancellation and manual fallback; no paid path, account or model substitution | Validate cancel and expiry from an actual scheduled read, provide one supported installation and cleanup runbook, and verify scoped audit evidence. |
| Structured terminal quota stop, exact Thread/request/settings identity, settled operations and recoverable checkpoint | A naturally occurring typed usage-limit stop on the supported fixture; verified recovery point with no ambiguous local effect. Existing controlled pauses do not prove this behavior. |
| Durable scheduling with the Controller and App Server parked and fail-closed reattachment | Basic same-boot OS delivery is separable from natural reset. One real scheduled read passed delivery and persistence. Repeat delivery on the revised live service and controlled host recovery still require verification. [Scheduled read outcome](../../evidence/live/scheduled-quota/report.md) |
| Same-Thread remaining work exactly once after confirmed authorization; independently verified completion and refusal handling | Confirm natural rollover, reviewed eligibility semantics or explicitly approved alternate policy, then bounded reactive end-to-end experiments covering accepted, refused and indeterminate starts. Automatic launch stays disabled pending gate and approval. |

Defer proactive token prediction and threshold optimization, cross-provider transfer, arbitrary external side-effect recovery, platform expansion and scheduled-performance tuning. Keep the tested profile narrow enough to block any unprovable external effect. Existing M5–M7 gates remain for those broader claims. A Codex-only scope does not waive the current M2/M4 gates, official release criteria or M6.2 fixed 15% NO-GO. [Roadmap](../roadmap.md) [Frozen comparison](../../evidence/m6/comparison.md)

## Offline integration boundary

The file-only Controller restart fixture gains a reactive lane. Its terminal failure evidence binds a structured non-retrying limit error and a matching terminal notification to the native Thread, Turn and persisted history. Recorded local writes require paired native item receipts and the existing drain and manifest checks. A new process reopens the database from a generated user-timer projection and revalidates the exact Wake and clock witness before the existing exclusive lease. It reads a bounded synthetic quota reply and checks the original scope before emitting one file-only continuation. The projected timer is not registered in this fixture. Earlier live timer delivery and real quota reads remain separate evidence. None of these fixtures enables executable quota telemetry or live dispatch.

### Canary authorization and outcomes

The proposed grant is single-use. Bind it to the current task generation and revision, verified checkpoint and original failed Turn, selected reset hint, exact persisted Thread, same account and model, and the complete execution-settings and workspace fingerprints. Reject expired or revoked authority, cancellation, an active native owner, mismatched settings and any pending effect. A successful preflight read for the same scope must be performed after the hint and within the grant immediately before issue. A provider denial or missing reliable scope makes the candidate ineligible. A true ordinary-use signal, when available and attributable, is corroboration for the separately approved trial. Missing provider measurement age or meter applicability stays unknown. It cannot satisfy the current automatic gate.

For the proposed first run, permit one operator-confirmed grant lasting at most two minutes and exactly one new remaining-work Turn on the owned fixture. Consume the grant and commit the command before sending. A successful native receipt is evidence of acceptance for that Turn only, then evaluate the artifact and completion oracle. A structured rejection or unknown delivery/receipt ends the episode and is recorded separately. No resubmit, new Thread, account/model switch or paid path. Provider-internal work within one Turn may consume tokens and may have side effects, so the fixture uses a reviewed local operation set and original acceptance checks. This is a proposed evidence-gathering exception for one explicitly authorized test. It does not pass M2/M4, approve the canary, or authorize a production policy.

## CLI and operator flow

The first MVP uses a local installation and one supported Ubuntu/Codex pairing. The [current registration CLI](operator-contract.md#use-the-current-registration-cli) provides the local registration and removal flow while the live gate is closed. The names below marked proposed describe the live interface after gate acceptance.

| Step | Interface |
| --- | --- |
| Install and check | Install the reviewed Codex-only bundle and use the existing native Codex sign-in. Run `python3 -m continuum setup-status --provider codex` as a diagnostic. Keep the private SQLite state outside the workspace with owner-only permissions. Setup should inventory App Server compatibility and the user systemd manager without installing timers or altering linger. |
| Run | Proposed `continuum run --db /private/tasks.db --workspace ./project -- "original task"`. Create one owned native Thread and show the task ID, contract and wait deadline before granting managed work. Attaching to arbitrary already active native Threads is outside this initial scope. |
| List and inspect | Reuse `continuum status --db /private/tasks.db --task TASK --generation 1` and `continuum history` with the same selectors. The existing CLI supports these on simulation databases. Proposed bare `status --db …` lists owned tasks with state, reason, revision, next Wake and expiry. Keep this as one status surface. |
| Cancel | Reuse `continuum cancel --db … --task TASK --generation 1 --revision REV --confirm`. Today the simulation command also needs `--at`. The proposed live adapter obtains trusted local time, retires the SQLite Wake before removing its unit, and never reckons an already-issued Turn canceled until reconciled. |
| Manual recovery | Inspect history and unresolved effects. Once the managed Wake is canceled or blocked and the native owner is idle, the operator can use the native `codex resume <thread-id>` under the original settings. Ambiguous effects require human reconciliation before continuing. |
| Remove | Proposed bundle removal retires managed reservations, stops and removes only Continuum-owned user units and their stamps, and confirms the resulting empty projection. Retain checkpoint/audit data by default. Purge that private data only by explicit choice. Preserve original worktrees, Codex history and any unrelated units. |

Keep setup defaults small. The following is a proposed local policy example; current releases do not load it.

```toml
state_db = "/home/example/.local/state/continuum/tasks.db"
resume_mode = "manual"
max_wait_seconds = 1800
max_resume_turns = 1
```

Production readiness still needs a supported install/remove drill, opt-in task creation, trusted time and isolated ownership integration, confirmed natural rollover, a separately authorized provider-limited canary or the original quota gate, and live refusal/ambiguity/cleanup evidence. A first proposed live integration retains one isolated local fixture, one naturally occurring typed limit, one durable checkpoint and one callback-triggered reread. An approved canary could use one remaining-work Turn as above. No comparison inference, prediction or cross-provider launch is part of this scope.

### Offline Canary rehearsal

Add the candidate as a separate, file-only path through the existing restart fixture. The operator's explicit approval covers one exact Wake, full persisted execution binding, original failed Turn and a maximum two-minute interval. The Wake identity includes the durable checkpoint and revision. The recovered native history must still match the recorded terminal Turn and original request. Read a synthetic receipt after the original reset hint and within the grant, using its injected local receipt time. Absent known denial, incomplete provider precision, sample time or meter coverage stays unknown and creates no live eligibility. Decline malformed receipts or unconfirmed account identity. Do not open the native App Server on this path.

The durable checkpoint marks the Canary-only path, which cannot fall back to ordinary fixture admission when the grant is missing. The callback refuses to reclaim an earlier Canary Lease even after its TTL. Use the existing atomic Wake retirement and command issuance for the simulated Turn. Reconciliation handles an ambiguous simulated send and prevents a second attempt after restart. Track the distinction between a structured provider rejection and uncertain delivery in the fixture outcome. Neither reopens the Wake. The existing automatic gate and operator CLI remain disabled for real execution.
