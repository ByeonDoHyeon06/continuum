# Task portability and explicit provider handoff

Status: approved design extension; M1.2a in-memory contract implemented and locally tested, 2026-12-05. No real cross-provider handoff is implemented or verified. This document defines the full target protocol; see [lifecycle contract](lifecycle-contract.md) for the implemented subset. D013–D016 in [decisions](../decisions.md) record the change.

## Two distinct operations

| | Resume | Transfer |
| --- | --- | --- |
| Purpose | Continue the same provider session after a planned pause | Continue the same task in a new, explicitly selected provider session |
| Trigger | Authorized quota recovery or manual same-session resume | Explicit user authorization for this task, destination and data scope |
| Identity | Same task, scope generation, execution binding, model/reasoning and native session | Same task and scope generation; new execution binding, ownership epoch, provider session and freshly authorized destination configuration |
| Context | Existing native history plus compact supplementary checkpoint | Portable checkpoint and validated workspace/artifacts; no assumption of native transcript compatibility |
| Failure | Wait, reconcile or block | Preserve checkpoint, reconcile uncertain execution; never silently fall back or switch again |

Initial activation authorizes same-session continuation only. Low source quota is never itself permission to transfer. No automatic quota-driven rotation, account fallback, permission carryover or model downgrade. A provider change may be user-authorized but must be disclosed and measured separately from the quality-preserving same-session path. Respect provider limits, policies and data-handling constraints.

## Identity and ownership contract (M1.2a)

Separate the immutable RequestContract from the execution binding before durable persistence. Logical target shape (the current Python subset is in lifecycle-contract.md; persistence and adapter details remain open):

- RequestContract: task_id, scope_generation, original_request_ref/digest, resolved_scope_ref/digest, acceptance criteria, global expiry and attempt budget, opt-in provenance.
- ExecutionBinding: binding_id, ownership_epoch (monotonic), provider, opaque account ref, exact native session ID, workspace identity, model/reasoning/configuration fingerprint, destination-specific authority envelope and its fingerprint.
- ExecutionAttempt: unique attempt ID or monotonically increasing sequence, binding ID, epoch, receipt, revision, state. A transfer does not reset request-level attempt/deadline limits. A destination's authority may narrow, not silently expand, the original task authorization.
- TransferIntent: unique transfer_id, exact source binding/epoch, target provider/account/workspace/config, explicit authorization reference and expiry, permitted data classes, checkpoint reference/digest, state and receipts. Single-use, revocable, no reusable blanket authorization.
- PortableCheckpoint: versioned provider-neutral schema described below.

Task ID and scope generation survive transfer; only binding/ownership epoch changes. A genuinely changed user objective requires a new scope generation, not a transfer. Every launch, wake, completion, lease and mutation receipt is fenced by task ID, generation, binding ID, ownership epoch, revision and attempt as applicable. Native auto-resume is disabled or demonstrably coordinated before transfer. A stale callback must no-op even if cancellation of an external scheduler fails.

M1.2a in-memory correction has been implemented before M1.3's first persistent schema. M1.3 implements local atomic intent, receipt and ownership lineage persistence and decoded-state consistency checks; authenticated approvals and real process ownership remain future gates. Keep exact-binding checks for ordinary resume. Do not reinterpret an arbitrary mismatch as an allowed transfer. Provider-side live execution remains blocked pending E-M0-02 and the M4 gate. Use fake providers for the ownership protocol until M5.

## Portable checkpoint v1 (M1 schema, M3 capture)

Required logical content: schema version; immutable task/scope references and digests; original criteria and per-criterion evidence/status; source binding/epoch and checkpoint ID; confirmed progress; next safe action; open blockers and risks; tool-operation receipts or explicitly unresolved operations; artifact/workspace manifest; creation time; integrity digest. Native history may be referenced locally for same-session resume but is not exported by default.

For coding work, the manifest identifies repository/worktree, base commit, HEAD, branch, staged and unstaged changes, allowlisted untracked artifacts, relevant submodules/large files and test commands/results with source revision or manifest digest. A hash is not a substitute for artifact bytes; for a shared workspace, verify actual content and identity. Do not automatically commit, stash, reset, push, or copy arbitrary untracked files. Exclude credentials, environment files, secrets, ignored files and unrelated workspace content by default; require explicit review for permitted exceptions and never export provider credentials. Non-coding work carries allowlisted artifact references and evidence.

Separate deterministic capture (Git state, observed receipts, test artifacts, hashes) from model-authored notes. Notes are untrusted data, not new authority. No fabricated test evidence; unknown status remains unknown. Bound checkpoint size, avoid repeated summaries, prefer structured evidence. The destination rechecks original scope, artifact state and relevant verification rather than trusting the source model's claims. If sensitive or unportable context is essential, block instead of silently omitting it.

## Transfer protocol (M5, same host first)

1. User explicitly selects the destination, approves its configuration, data disclosure, workspace and bounded budget, and creates a single-use transfer intent. Verify destination capability/authentication and applicable policies before acting; do not use a model call for eligibility checks.
2. Drain source at a safe boundary, reconcile incomplete operations, capture a durable checkpoint and verify actual workspace/artifact state. If source cannot be confirmed stopped, or an external mutation has ambiguous outcome, block.
3. Revoke source wake/lease and prevent native resume. Under a task/workspace ownership transaction, persist the intent and next ownership epoch. Do not grant destination write authority until source has demonstrably quiesced. Lease expiry alone cannot stop a process that still writes.
4. Create a new destination session under a fresh, least-privilege authority; persist identity and launch receipt. If session creation is ambiguous, reconcile before retry; do not create another session blindly.
5. Supply the approved checkpoint and workspace through supported host APIs. Validate digests, branch/dirty state, original criteria, config and permission constraints. Start only when destination readiness and current ownership are verified.
6. Continue same request and criteria, not a newly resolved roadmap item. Record accepted transfer receipt and keep auditable source/destination lineage. Only the current epoch can complete the task; old wakes and receipts are rejected.
7. On cancellation or failure, stop unattended execution, preserve evidence and report. A destination that might have run or modified state must be reconciled before any rollback or renewed transfer. Returning to source requires a fresh user-approved intent and new epoch; no implicit rollback/restart.

Suggested operator interface (illustrative, not implemented): status TASK; transfer TASK --to claude-code; inspect-transfer TRANSFER; approve-transfer TRANSFER; cancel TASK. Approval must show destination, scope, artifact disclosure, model/configuration and budget, and must not be self-issued by an agent. An unattended transfer authorization is outside the initial scope; an agent cannot grant one to itself.

## Cross-machine extension (deferred)

Start with one verified local worktree and one controller-owned source/destination pair. Later, a portable bundle may carry allowlisted patch/artifacts with manifest/digests, source base revision, integrity checks and explicit destination import. Reconstruct in an isolated workspace and validate exact staged/unstaged content, binary/untracked artifacts and tests before writes to an existing repository; conflict or incomplete restoration blocks. Do not silently fetch/push or transfer secrets. Remote ownership requires a trusted fencing/coordination mechanism across hosts; local SQLite or a copied checkpoint alone cannot ensure exclusivity. No cloud sync, cross-machine automation or web chat support claimed in M5 baseline.

## Evidence and release gates

First real path is Codex → Codex (M4); then a separately verified Claude Code adapter and an explicitly approved Codex → Claude Code transfer on the same host (M5); Gemini follows with its own capability evidence. Hosted surfaces remain research targets. Support is direction-specific; a working Codex → Claude transfer does not prove Claude → Codex or any other pair.

M1: in-memory identity, epoch, cancellation and old-owner tests passed; strict wire schema and persistence are locally tested in M1.3; fake-host stale-wake and actual ownership tests remain gates; no live launch. M3: checkpoint reproducibility, dirty state, omission, secret redaction and tamper tests. M4: exact-session resume and source-stop evidence remain mandatory. M5: real same-host transfer with source quiescence, fresh destination authorization, equivalent task criteria, verified artifact state, no parallel writers, no duplicate side effects, terminal and stale-wake rejection, cancellation/crash/ambiguous-launch recovery, permission and disclosure rejection. M6: separate matched transfer evaluation with fixed source/target models and same target provider baseline, not mixed with same-model resume results. No general support or stable transfer claim without evidence.

See [architecture](architecture.md), [recovery](recovery.md), [security](security.md), [compatibility](compatibility.md), and [evaluation](evaluation.md).

## M3.2 shared-workspace implementation

[Capture contract](capture-contract.md) implements explicit offline capture of actual allowlisted changed Git index/worktree hashes and synthetic source evidence, reusing PortableCheckpoint v1. This is a shared-workspace verification path, not a portable byte bundle or a real transfer. Mandatory revalidation and restoration/ownership integration remain gated.

## M3.3 bounded handoff preview

[Handoff contract](handoff-contract.md) implements pure synthetic native routing and transfer packet preview with exact source and original request/scope, optional explicitly necessary notes and reviewed digest checks. No actual transfer, authenticated approval, artifact reconstruction or execution authority. M3.4/M4/M5 remain separate gates.
