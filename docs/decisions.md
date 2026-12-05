# Architecture decisions

Status: D001–D009 baseline approved by the owner on 2026-12-05; open implementation choices remain subject to M0 evidence. Record changes with date, alternatives, rationale and evidence.

| ID | Accepted design decision | Rationale |
| --- | --- | --- |
| D001 | Provider-neutral core + capability adapters | No dependency on Codex Goals or any single host |
| D002 | Request-scoped opt-in and immutable scope | Resume only the authorized task, not a new roadmap item |
| D003 | Deterministic monitoring/control; model assistance only at semantic handoff when required | Preserve inference budget and quality |
| D004 | Adaptive reserve with measured uncertainty; native-first fallback | Minimize forced interruption and wasted capacity |
| D005 | Native session history + minimal supplementary checkpoint | Avoid full repeated summaries and preserve original context |
| D006 | Durable scheduler + generation/lease/idempotency | Handle restart and stale/duplicate wake safely |
| D007 | Quality and measured user-facing performance over arbitrary size limits | Complexity is justified by evidence, not line count |
| D008 | Verified support matrix with explicit degraded modes | No unsupported cross-platform promises |
| D009 | Local-first default; no autonomous cross-account/model changes | Respect privacy, permissions and provider limits |

## Provisional decisions from E-M0-03

See [M0 disposition](research/m0-disposition.md). Accepted for offline implementation via PR #3; subject to measured product performance:

| ID | Decision | Rationale |
| --- | --- | --- |
| D010 | Python >=3.11 resident Core; SQLite transactional local state | Local transaction checks pass; avoid high measured Python subprocess startup overhead with persistent process; revisit after profiling |
| D011 | Controller-owned reference adapter; fake scheduler first | Codex app-server candidate, no assumption of arbitrary UI session access; native scheduling deferred to M4 |
| D012 | Offline development separated from live provider gate | No installed CLI; live E-M0-02 required before actual operation and M4 exit; no provider support claim |

## Accepted portability decisions (2026-12-05)

See [task portability](design/task-portability.md). These extend the approved baseline without weakening its safety constraints; approved for continued offline implementation; live execution remains gated.

| ID | Decision | Rationale |
| --- | --- | --- |
| D013 | Distinguish same-session resume from explicit cross-provider transfer | Preserve native history and unchanged execution configuration for automatic resume; new provider requires fresh authorization |
| D014 | Separate immutable request/scope from execution binding and ownership epoch before persistence | Same task may transfer without changing its objective; fence old owners, wakes, events and receipts |
| D015 | Common portable checkpoint and verified artifact manifest | Transfer task evidence, not incompatible native session histories; revalidate workspace and tests |
| D016 | Same-host Codex → Claude Code after verified Codex → Codex; Gemini follows | Avoid premature remote coordination and unsupported hosted-control claims; direction-specific evidence |

## Experimental M2 policy decision (2026-12-05)

D017 (candidate, pending replay): preserve exact quota units and require independent window inventory; use bounded observation history and empirical upper consumption-rate quantile with measurement error/age margin, configurable cold-start floor and all-window finish exception. Reject live/unknown coverage in the offline policy. Thresholds and cost estimates are not calibrated; compare against fixed and reactive policies before accepting them. See [quota contract](design/quota-contract.md).

## M2.5 experimental disposition (2026-12-05)

D018 (proposed for review): retain existing experimental implementation, do not adopt the diagnostic configuration or claim adaptive superiority. M2.5 found zero qualifying parameter combinations and the held-out diagnostic failed the proposed practical gate. Decide between redesigned prediction and an explicitly conservative fixed/native fallback before closing the policy gate. Do not relax live verification, task scope or quality requirements. See [calibration contract](design/calibration-contract.md) and [evidence](../evidence/m2/calibration.md).

## M2.6 owner-approved research direction (2026-12-05)

D019: separate quota runway and task-completion ETA; use opt-in, local, scoped metadata and distinguish censored from completed observations. Keep the original reserve policy unchanged unless the combined predictor passes comparative gates. M2.6a uses synthetic records and a conservative empirical interval; no real user history collection or deployment is authorized, and no practical improvement was found. M2.6b/c continue research. See [ETA contract](design/eta-contract.md).

D020 (experimental, not adopted): compare phase-conditioned joint completion demand/time with available native-window budgets, treat censoring conservatively and separate lag risk from future demand. Use only synthetic phase labels and static scoped archives in M2.6b. Both fresh synthetic suites fail the existing practical gate despite limited gains; retain defaults. See [context ETA contract](design/context-eta-contract.md).

D021 (proposed disposition): M2.6c multi-cycle replay fails the predeclared elapsed-time screen. Keep ETA research opt-in/offline and retain defaults; consider a simpler conservative fixed/native fallback and actual telemetry feasibility before further predictor tuning. No fallback adopted and no milestone or release gate waived. See [multi-cycle contract](design/multicycle-contract.md).

## M2.7 owner-approved integration direction (2026-12-05)

D022: keep experimental predictors isolated from execution decisions; prepare a configurable fixed-reserve baseline for offline integration and opt-in shadow diagnostics, then local scoped metadata and bounded real telemetry. Provisional 15% matches a synthetic comparator, not a calibrated production setting. No changes to earlier research defaults or live authority. No actual user-history collection or live host operations authorized by this code. See [shadow contract](design/shadow-contract.md).

D023 (owner-directed offline scope review; effective after PR #17 merge): M2.7d closes offline integration review, not the original live M2 exit. Proceed with M3.1 and later reviewed M3/M4 synthetic work in order under D012. Explicit fixed baseline selection for recheck; adaptive research/default APIs and shadow separation retained. Live telemetry, policy adoption, authenticated host authority and release gates remain open. See [offline disposition](design/m2-offline-disposition.md).

## M3.1 synthetic drain contract (2026-12-05)

D024: require a complete operation inventory, settled outcomes and explicit quiescence for the new offline checkpoint path; fence the episode by exact task revision/attempt/owner and enforce an exclusive deadline. Forced, unknown or post-drain activity blocks instead of blindly replaying. In-memory synthetic evidence only; durable capture and live authentication remain separate. See [drain contract](design/drain-contract.md).

D025: reuse PortableCheckpoint v1 and SQLite journal transaction for scoped durable capture; reserve capture:v1 references binding source revision and evidence digest. Verify actual allowlisted changed index/worktree hashes in a trusted shared workspace; do not copy arbitrary bytes or assert host quiescence. Legacy mock paths remain distinguishable; mandatory resume verification and independent artifact restoration are future work. See [capture contract](design/capture-contract.md).

D026: use a fixed minimal native continuation signal; create a separate bounded local transfer preview only for an explicit distinct destination. Preserve exact original text digests and criteria; optional notes are untrusted and require approved disclosure. Require exact reviewed packet digest, with no inference or live execution authorization. See [handoff contract](design/handoff-contract.md).

D027: reconcile durable synthetic captured checkpoints transactionally against exact current host/source evidence and an explicitly authorized workspace inspection. Persist wake consumption or blocking with the observation and reason; ambiguous launch never automatically retries. For evidence-bearing checkpoints reject direct wake, launch, quota-denial retry and transfer paths pending reconciled integration. Legacy mock fixtures remain distinguishable. See [reconciliation contract](design/reconciliation-contract.md).

D028 (offline test protocol): use dedicated disposable test subprocess SIGKILL at exact journal/commit boundaries, real SQLite reopen and shared Git fixture verification, and competing wake consumers. Two GitHub-hosted Linux runs verified 231/231 tests each; M3 offline evidence is complete pending PR #18 review and merge. M4.1 synthetic work may then proceed under D023. Preserve live adapter and release gates. See [fault-injection protocol](design/fault-injection-contract.md).

D029 (M4.1): select existing transactional SQLite wakes as authoritative outbox, with read-only bounded pull scheduler and disposable projection instead of a second durable timer registry. Exact ticket revalidation is advisory only, not a lease or execution authority. PR #18 merged; M4 offline may proceed under D023. Real timer/host integration and live gates remain open. See [scheduler contract](design/scheduler-contract.md).

D030 (M4.2): use transactional SQLite v2 pre-dispatch leases and a one-shot issued launch candidate, not a renewable launch permission. A held lease can expire before issue; an issued outcome requires reconciliation and cannot be reissued. Exact native continuation and command-bound receipt are synthetic only; real native arbitration and launch remain gated. See [lease contract](design/lease-contract.md).

D031 (M4.3): persist a scoped fixed quota policy and claimed probe/attempt in SQLite v3 before observation. Use shared M2 bounded backoff and conservative limiting reset hints; atomically defer or issue once only after a fresh mocked ALLOW. No legacy bypass while managed, no real provider read or post-dispatch retry. Live verification remains mandatory. See [quota recheck](design/quota-recheck-contract.md).

D032 (M4.4): use explicit task-fenced synthetic host events and a durable journal-head hold rather than installing OS listeners or introducing a second scheduler store. Invalidate interrupted probes while preserving their budget; require fresh authority, idle session and workspace revalidation on return. Block native intervention or ambiguous issued outcomes; cancellation and exact completion are terminal. See [host lifecycle](design/host-lifecycle-contract.md).

D033 (M4.5): exercise existing modules in a composed offline multi-cycle trial with actual disposable Git bytes and independent reference, and verify later-cycle failure paths. Offline completion is not a live exit or M5 authorization; require explicit disposition after review. See [E2E contract](design/e2e-contract.md).

D034: after PR #19 merged and owner go-ahead, permit reviewed M5 offline preparation only, retaining real M0/M2/M3/M4 and original M5 transfer/release gates. D035: separate environment-scoped capability evidence and explicit advisory mode negotiation from execution; a shared discovery conformance suite validates stable typed reports but never grants dispatch authority. See [disposition](design/m5-offline-disposition.md) and [contract](design/adapter-contract.md).

D036: use exact thread-ID-only Codex App Server read/resume fixture planning, fixed native continuation text, bounded response and settings-subset review, and explicit synthetic authority/native coordination. Never infer safe pause from interrupt acknowledgement or mutate a Goal implicitly. No transport or live permission. See [Codex contract](design/codex-adapter-contract.md).

D037: use Claude Code documented status-line and hook inputs as bounded, redacted advisory diagnostics; never infer quiescence, completion or replenishment from missing/elapsed windows or turn-end signals. Pure exact UUID interactive resume candidate only, no mode/settings override or implicit native continuation mutation. No real adapter execution. See [Claude contract](design/claude-adapter-contract.md).

D038: after PR #25 merge and owner go-ahead, permit reviewed M6.1/M6.2 synthetic evaluation only. Freeze five comparator arms, inputs, primary endpoint and practical screen before outcomes; no live or policy adoption. See [M6 disposition](design/m6-offline-disposition.md) and [protocol](design/m6-benchmark-protocol.md).

## Open decisions for M1 onward

- Runtime packaging, cross-platform compatibility, startup/idle CPU and memory; reevaluate D010 against measured product overhead.
- Host-controlled wrapper vs attach-to-existing-session integration; no assumption that an installed skill can control arbitrary desktop sessions.
- Per-provider quota telemetry and cooperative safe-pause mechanisms, especially hosted chat surfaces.
- Threshold calibration, observation cost, semantic handoff budget and handling unknown completion signals.
- Scheduler backends, offline/host-sleep behavior, persistence and coordination with native auto-continue.
- License and distribution channels; no license chosen by this baseline.
- Supported operating systems and further adapter sequencing based on evidence; initial transfer direction proposed in D016.
- Destination session creation/receipt semantics, authenticated approval ingress, provider disclosure policy, durable transfer-intent uniqueness, portability schema bounds and trusted cross-host fencing (future).
