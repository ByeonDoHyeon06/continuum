# Controller restart validation

[PR #28](https://github.com/ByeonDoHyeon06/continuum/pull/28) preserves the [first failure](../../evidence/live/execution-control/first-trial.md) and [second pass](../../evidence/live/execution-control/second-trial.md). Its passing case used one injected pause and a driver that stayed alive while the App Server restarted. This proposal and offline trial address loss of the controller process too.

## Offline composition

Use the existing task store and lifecycle, drain episode, Git capture, pull scheduler, one-shot lease and reconciliation. The [offline bridge](../../experiments/live/controller_restart.py) is scoped to `fake:codex` and a file-only Codex JSON-RPC transcript. Reuse the Codex App Server parser and request planner, and the tested execution binding comparison from the live fixture. Keep profile files, workspace identity and the original request fingerprint pinned. Capture an ordered native history digest and original criteria through the existing checkpoint transaction. Use the existing clock and due wake projection with an injected test signal only. The synthetic readiness gate exercises lease issuance without any quota observation, threshold or scheduler registration.

A new worker opens the existing SQLite database and workspace from disk. A local kernel lock serializes competing bridge processes across issue, dispatch and acknowledgement. SQLite still owns the durable ticket and lease. The worker acquires the exact due ticket's lease before inspecting the fixture. The exact-ID history read must match the captured prefix, original request and interrupted turn. Exact-ID resume metadata must match the saved full execution binding and the authorized, idle, Goal-absent fixture state. Validate the workspace with M3 capture and again within lease issuance. Commit the issued candidate before emitting any turn request. A matching start response can confirm that attempt through reconciliation. If a response is lost or the old process died after issue, the next process blocks the unresolved attempt. It never reads a different session, turns a readonly resume RPC into launch proof, or retries the issued request.

The fixture transport records a would-be JSON-RPC dispatch on disk and returns canned wire bytes. It does not start App Server or contact a provider. The existing experiment that talks to the actual installed binary remains a separate, unsigned network-isolated metadata check. The new worker uses the production-shaped planner and durable state but retains all `fake:` fences. The same SQLite database remains authoritative for the task, wake, lease and journal. The fixture uses no extra durable command queue.

| Fault | Offline acceptance |
| --- | --- |
| Checkpoint content or row missing, or worktree changed | Refuse dispatch and preserve evidence. SQLite corruption prevents inspection and issue. |
| Two new controllers or a stale prior ticket | SQLite admits at most one exact lease/command, and the old revision is fenced. |
| Start reply lost or controller killed after issue | A new process never resends. Published outcome is blocked ambiguity with a durable issued-command trace. |
| Controller killed after checkpoint, before a subsequent dispatch | A fresh process can reconstruct an eligible attempt from durable state when the original contract, binding, host and workspace still match. |
| Repeated pauses | Each uses a fresh checkpoint/wake/lease under the same task and session. Count actual fixture commands and check original completion criteria independently. |

## Adapter and live trial contract

Before a live attempt, define a reviewed adapter for authenticated App Server start, stop and exact reattach. Derive operation receipts from matching native events and independent tool and filesystem checks. After quiescence, atomically commit the task/checkpoint/wake and close both the owned App Server and old controller. Verify both process exits. Start a new controller with only the approved state location and isolated workspace. Reopen the database, validate the checkpoint/history/settings, and acquire the same-session lease before a model request. The native `thread/resume` is still the recovery mechanism. The controller provides task/criterion binding, artifact verification, launch fencing and explicit ambiguity handling. This requires an adapter authority and admission contract before any real path can use lease issuance. Synthetic evidence and the legacy injected readiness boolean cannot furnish that authority.

The remaining work must complete once by an independent artifact oracle and persisted history. A real external operation requires separate independent settlement evidence. The database lease coordinates Continuum clients using this database. It cannot fence unrelated native clients. A controller-owned test home, native Goals disabled and evidence of the old server's exit are prerequisites. An active native process, divergence, unavailable history, a stale observation or an ambiguous start outcome blocks launch. Preserve any issued command in the journal.

## Proposed authorization

The first future live test would be one graceful controller-and-server restart after a durable checkpoint. Propose one dedicated persistent thread, two explicit model turn requests maximum, one targeted interrupt, one restart, no retries, and 180 s wall time including cleanup. Use the existing ChatGPT authentication read through the native client and the isolated test profile. One turn can make multiple underlying model requests and the installed public protocol exposes no verified hard token or billing cap for this mode. Report native counters separately from quota and billed amounts. No additional API billing, credit purchase, quota exhaustion, user-session attachment or scheduler registration.

Propose separate approval for a process-fault arm. One run with a killed owned controller after a durable checkpoint and one run with a deliberately lost launch receipt would each use at most two explicit turns, one interrupt and 180 s. The latter is expected to block without completing after the ambiguous receipt. A later two-pause case would use one run with at most three turns, two interrupts and 240 s. Keep these runs independent and halt each at an unexpected effect or ambiguity. No live arm is authorized by this document.

## Matched native comparison

Preregister the same original task and independent file oracle, base snapshot, Codex version, account, model, effort and permissions. Use a clean baseline and a checkpoint-plus-restart fault case. Fix the fault boundary, treatment order and acceptance criteria before execution. Record task completion and verification quality, duplicate effects and redo, intervention count, native token observations and wall time for active work, restart, wait and controller overhead. Preserve the M6.2 no-go and avoid inferring benefit from one successful fixture.

| Arm | Execution authority and comparison |
| --- | --- |
| Native exact-ID resume | Operator uses native App Server or CLI exact-ID resume. Record what history, artifact integrity and duplicate prevention work natively and how much manual work is needed. |
| Native Goals and supported auto-resume | Use the native mechanism available for the surface under test. Record goal ownership, eligibility and whether recovery requires an operator. Desktop eligible-chat startup recovery is a separate surface. Never run native and managed dispatch on the same test thread. [Goals](https://learn.chatgpt.com/docs/long-running-work), [desktop changelog](https://learn.chatgpt.com/docs/changelog) |
| Continuum recovery | Same native thread and fixed scope, with the task store, independent artifact checks, scoped leases and ambiguity handling. Compare only verified differences. |

Start with one matched run per arm per case, up to six runs in a separately authorized pilot. Propose at most two explicit model turns, one interrupt and 180 s per manual or managed run. For a Goals arm, the two-turn target must cover native starts as well. If a hard native start cap cannot be demonstrated, defer that arm pending explicit approval of an enforceable alternative and document the resulting comparison gap. This pilot is descriptive. Favor native delegation when it provides equivalent outcomes and recovery controls. Remove redundant managed wake or resume behavior if matched evidence shows no added safety or operator benefit. Retain a control only where it adds independently verified value. The existing live quota and release gates remain in force.

## Authorized single live trial implementation

The disposable runner uses an experiment-specific Codex binding and a separate injected-signal transition in the existing lease path. The ordinary scheduler and fake recovery lanes do not admit this binding. The disposable database keeps the original task, authority and settings fingerprints, exact native thread, checkpoint, Git manifest, history commitment and settled effect reference. A live observation and launch receipt must bind to that task. The controller holds the same local database process lock through dispatch and confirmation.

An outer timing process starts each controller with only the durable directory path and phase name. It waits for the first process to exit successfully before starting the second. The second controller does not read phase-one telemetry and receives no checkpoint data from the timing process. The controller checks scope, settled effects and the durable capture before issuing the one permitted continuation. The acknowledgement and matching native turn-start event confirm the issued lease before the controller admits B. The approved signal has no quota semantics. Failure after issue blocks further dispatch.

The [first authorized live run](../../evidence/live/controller-restart/first-live.md) passed the cooperative, graceful case. The evidence includes both process exits, revalidation in the new Controller, the command-bound launch receipt, and the last native token observations. The process fault and native comparison arms remain separate.
