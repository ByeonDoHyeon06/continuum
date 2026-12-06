# First live Codex Execution Control trial

**FAIL at managed continuation admission.** The test demonstrated a real operation-boundary interrupt and native exact-thread history recovery. It did not complete B or verify the full checkpoint/execution binding after restart. Execution Control and Integrated Continuity remain open.

[Sanitized trial record](first-trial.json). The executed driver source was committed as `414712769315cc63ea8a7559f61536eba3dab8a5`, with SHA-256 `9e13c6083c080723432721f366e78439faf034cf16184e80c35558486c497536`. The trial ran on Codex CLI 0.172.0 under the reviewed [execution control protocol](../../../docs/design/execution-control-trial.md).

## Scope and observed effects

The approved Linux test used one new persistent thread and two controller-owned stdio App Server processes. The workspace, Codex state and controller journal were in a disposable directory. Native Codex loaded existing authentication through a private read-only bind mount. The driver inspected only credential file metadata, sent no login or refresh request and attached to no existing thread. Effective test settings disabled native Goals, MCP integrations and network-capable tools, with read-only native permissions. The initial thread returned model `gpt-6.2-sol`, OpenAI provider, approval policy `never`, reviewer `user`, and null reasoning effort and service tier. Null records the absence of those values in the response. The driver sent no model or reasoning overrides.

One initial `turn/start` and one targeted `turn/interrupt` were submitted within **8.300 s** total. There were zero controller retries, zero second-turn submissions, and zero duplicate fixture calls. A committed once. B issued no write and the controller observed no unexpected tool or server request before it blocked. Both owned App Servers exited with code 0. The driver performed no scheduler registration, purchase, reset or quota-exhaustion procedure. The test covered controller-mediated local effects. External destinations and native shell cancellation were outside this fixture.

| Check | Observed result |
| --- | --- |
| A and safe boundary | A's exclusive write and native item completion were observed before the read-only barrier was held. The artifact and matching intent/receipt were checked. No unresolved writable fixture operation remained. |
| Interrupt to terminal | **12.943 ms** to the exact turn's `interrupted` terminal event. The pinned handler cancels pending requests before normal terminal notification. The driver sent no response that could execute the barrier. [Pinned transition handler](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/app-server/src/bespoke_event_handling.rs#L150-L175) |
| Interrupt to verified idle | **19.271 ms** to an idle `thread/read` with the exact interrupted turn, original request and completed A. A further one-second quiet window showed no new work before the checkpoint. |
| Checkpoint and restart | The controller durably wrote a checkpoint with A's verified hash, receipt watermark, request digest and execution binding. The replacement reached verified isolated startup configuration **899.377 ms** after the original server was reaped. |
| Native exact-thread recovery | `thread/resume` took **43.875 ms**. Exact thread ID, the original request, interrupted turn and completed A were verified in native history before comparison with the controller checkpoint. A full managed-recovery duration has no value because admission failed. |
| Managed continuation | `checkpoint-or-binding-mismatch` blocked the second `turn/start`. The executed build grouped digest, binding, request and artifact comparisons under one reason. It did not record which predicate failed. Post-restart end-to-end checkpoint integrity and exact setting preservation are unverified. |
| Token evidence | The first turn's native cumulative snapshot reported **21,661 total**, **21,594 input**, **67 output**, **10,624 cached input** and **0 reported reasoning output** tokens. Cached input is included in input. The final reported `last` snapshot was **10,856 total** and is a subset of the cumulative observation. Exact billed tokens, quota delta, underlying provider request count and internal transport retries are unknown. |

## Disposition

Codex supplied turn interruption, durable task history and native reopening on the exact thread ID. The Continuum trial driver supplied the injected boundary, artifact/receipt verification, checkpoint, and a fail-closed decision before dispatching continuation. This trial establishes where those controls acted. A matched native control and Goals run are still needed to measure an incremental benefit.

The follow-up driver separates checkpoint digest, identity/request, artifact and execution-setting checks. It records which binding field names differ without publishing values or permitting a mismatched continuation. That change was tested offline. The original live record is unchanged. The seven driver tests cover duplicate operation/response loss, stale or early requests, unsettled writes/barriers, ambiguous launch, checkpoint alteration, binding drift, and deadline admission. No second live run was performed.

At the trial check, [PR #27](https://github.com/ByeonDoHyeon06/continuum/pull/27) and [PR #28](https://github.com/ByeonDoHyeon06/continuum/pull/28) were both open and unmerged. The M6.2 offline no-go and the [original Phase A measurement](../phase-a/quota-read.json) are preserved.
