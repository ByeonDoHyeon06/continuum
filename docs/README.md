# Documentation

The repository provides a source-checkout Codex preview. Current work focuses on implementing the Codex-first MVP, followed by integrated validation and daily-use stabilization. Use the roadmap for current status and the milestone plans for their original engineering gates.

## Start here

| Audience | Entry point |
| --- | --- |
| Users | [README and quick start](../README.en.md) · [한국어 README](../README.md) · [Usage and recovery](design/integrated-continuity-rehearsal.md) |
| Contributors | [Roadmap](roadmap.md) · [MVP plan](design/codex-first-mvp.md) · [Current architecture](design/architecture.md#current-codex-preview) · [Contributor instructions](../AGENTS.md) |
| Reviewers | [Project reassessment](research/project-reassessment.md) · [Live gates](design/live-validation-gates.md) · [M6.2 result](../evidence/m6/comparison.md) |

## Design contracts

These documents include implementation contracts and historical proposals. Check their evidence level and the roadmap before inferring live support.

| Document | Responsibility |
| --- | --- |
| [roadmap.md](roadmap.md) | Milestone order, dependencies, status and release gates |
| [design/product.md](design/product.md) | Problem, user experience, scope, principles and success definition |
| [design/architecture.md](design/architecture.md) | Components, lifecycle, data contracts and invariants |
| [design/lifecycle-contract.md](design/lifecycle-contract.md) | Implemented M1 lifecycle contract and boundaries |
| [design/storage-contract.md](design/storage-contract.md) | M1.3 strict serialization, transactional local state and recovery boundaries |
| [design/skill-contract.md](design/skill-contract.md) | M1.4 opt-in skill protocol, fake-provider simulation and manual fallback |
| [design/operator-contract.md](design/operator-contract.md) | M1.5 local simulation operator and redacted structured events |
| [design/usage-policy.md](design/usage-policy.md) | Quota semantics, predictive reserve, checkpoint triggers and fallback |
| [design/quota-contract.md](design/quota-contract.md) | M2.1–M2.2 offline observation contract and reserve candidate |
| [design/eligibility-contract.md](design/eligibility-contract.md) | M2.3 offline quota recheck, limiting-window reset hints and bounded retry |
| [design/replay-contract.md](design/replay-contract.md) | M2.4 synthetic first-stop replay, fixed/reactive comparisons and negative findings |
| [design/calibration-contract.md](design/calibration-contract.md) | M2.5 calibration, held-out gate, profiling and no-go disposition |
| [design/eta-contract.md](design/eta-contract.md) | M2.6 dual-time prediction, synthetic history and initial no-go |
| [design/context-eta-contract.md](design/context-eta-contract.md) | M2.6b phase-conditioned joint prediction, limited gains and gate result |
| [design/multicycle-contract.md](design/multicycle-contract.md) | M2.6c multi-cycle simulation, costs and policy no-go |
| [design/shadow-contract.md](design/shadow-contract.md) | M2.7 provisional baseline, opt-in shadow diagnostics and local learning plan |
| [design/learning-contract.md](design/learning-contract.md) | M2.7b synthetic local journal, censoring, retention and privacy boundaries |
| [design/codex-telemetry-contract.md](design/codex-telemetry-contract.md) | M2.7c one-shot Codex diagnostic, unknown precision/coverage and blocked live gate |
| [design/m2-offline-disposition.md](design/m2-offline-disposition.md) | M2.7d offline/live gate split and next M3.1 scope |
| [design/recovery.md](design/recovery.md) | Durable handoff, resume, scheduling and crash consistency |
| [design/drain-contract.md](design/drain-contract.md) | M3.1 synthetic cooperative drain, fences, deadline and safe boundary |
| [design/capture-contract.md](design/capture-contract.md) | M3.2 durable synthetic evidence and shared Git artifact integrity |
| [design/handoff-contract.md](design/handoff-contract.md) | M3.3 bounded native signal, transfer preview and review digest |
| [design/reconciliation-contract.md](design/reconciliation-contract.md) | M3.4 restart reconciliation, conservative blocking and atomic wake fencing |
| [design/fault-injection-contract.md](design/fault-injection-contract.md) | M3.5 process fault harness, two verified CI runs and offline disposition |
| [design/scheduler-contract.md](design/scheduler-contract.md) | M4.1 durable pull scheduler and disposable projection |
| [design/lease-contract.md](design/lease-contract.md) | M4.2 exclusive pre-dispatch lease, one-shot native candidate and receipt fence |
| [design/quota-recheck-contract.md](design/quota-recheck-contract.md) | M4.3 durable synthetic probe, policy, retry and deferral |
| [design/host-lifecycle-contract.md](design/host-lifecycle-contract.md) | M4.4 durable host hold, revalidation and user intervention |
| [design/e2e-contract.md](design/e2e-contract.md) | M4.5 composed offline multi-cycle trials and live exit boundary |
| [design/task-portability.md](design/task-portability.md) | Explicit cross-provider transfer target protocol, common checkpoint, identity and ownership (in-memory subset implemented) |
| [design/m5-offline-disposition.md](design/m5-offline-disposition.md) | M5 offline/live scope and preserved gates |
| [design/adapter-contract.md](design/adapter-contract.md) | M5.1 typed capability evidence and discovery conformance |
| [design/codex-adapter-contract.md](design/codex-adapter-contract.md) | M5.2 Codex offline fixture planner and live verification boundary |
| [design/claude-adapter-contract.md](design/claude-adapter-contract.md) | M5.3 Claude status-line, hook fixtures and exact session candidate |
| [design/m5-transfer-conformance.md](design/m5-transfer-conformance.md) | M5.3a offline transfer conformance |
| [design/gemini-adapter-contract.md](design/gemini-adapter-contract.md) | M5.4 Gemini CLI offline discovery, hook fixtures and exact session candidate |
| [design/hosted-api-research.md](design/hosted-api-research.md) | M5.5 hosted and API-backed surfaces research and acceptance design |
| [design/m5-integration-review.md](design/m5-integration-review.md) | M5 offline evidence, live blockers and proposed next disposition |
| [design/packaging-contract.md](design/packaging-contract.md) | M5.6 deterministic offline skill packages and setup diagnostics |
| [design/compatibility.md](design/compatibility.md) | Provider capabilities, integration strategy and evidence levels |
| [design/security.md](design/security.md) | Authorization, privacy, safety, and operational controls |
| [design/m6-offline-disposition.md](design/m6-offline-disposition.md) | Authorized narrow M6 offline scope and retained live gates |
| [design/m6-benchmark-protocol.md](design/m6-benchmark-protocol.md) | M6.1 frozen synthetic fixtures, baselines and scoring |
| [design/m6-replay-execution.md](design/m6-replay-execution.md) | M6.2 matched synthetic execution and evidence transport |
| [design/evaluation.md](design/evaluation.md) | Comparative benchmarks, metrics, acceptance and go/no-go |
| [decisions.md](decisions.md) | Proposed architectural decisions and unresolved questions |

## Research

- [M0 feasibility investigation and probe protocol](research/m0-feasibility.md)
- [Read-only Codex protocol probe](research/m0-codex-read-probe.md)
- [M0 disposition and runtime evidence](research/m0-disposition.md)
- [Live validation gates](design/live-validation-gates.md)
- [Phase A live quota report and evidence](../evidence/live/phase-a/report.md)
- [Cold and resident live quota costs](../evidence/live/quota-performance/report.md)
- [First scheduled live Shadow read](../evidence/live/scheduled-quota/report.md) and [later consumed-Wake callback verification](../evidence/live/scheduled-quota/consumed-wake.md)
- [Codex 0.172.0 telemetry source review](research/codex-0.172.0-telemetry.md)
- [Isolated execution control trial](design/execution-control-trial.md)
- [Controller restart validation](design/controller-restart-trial.md)
- [Codex integrated validation and native comparison](design/codex-integrated-validation-plan.md)
- [Parked App Server and natural reset validation](design/codex-parked-wake-validation.md)
- [Codex-only reactive MVP proposal](design/codex-reactive-mvp.md)
- [Codex Experimental Runtime and first live trial proposal](design/codex-experimental-runtime.md)
- [Codex native workspace and cancellation experiment](design/codex-native-workspace.md)
- [Native Runtime continuity Pilot and read-only scheduling](design/native-continuity-pilot.md)
- [Integrated Continuity approval, rehearsal and Canary proposal](design/integrated-continuity-rehearsal.md)

## Milestone plans

| ID | Plan |
| --- | --- |
| M0 | [Documentation and feasibility](milestones/m0-foundation.md) |
| M1 | [Task lifecycle and skill contract](milestones/m1-lifecycle.md) |
| M2 | [Quota observation and reserve engine](milestones/m2-reserve.md) |
| M3 | [Graceful checkpoint and safe pause](milestones/m3-checkpoint.md) |
| M4 | [Scheduling and reliable resume](milestones/m4-resume.md) |
| M5 | [Provider integration and portability](milestones/m5-adapters.md) |
| M6 | [Benchmark and performance optimization](milestones/m6-evaluation.md) |
| M7 | [Hardening and stable distribution](milestones/m7-release.md) |

## Maintenance rules

The roadmap must not duplicate the detailed implementation plans. Milestone plans specify scope, work packages, deliverables, tests and exit gates. Shared behavioral contracts live in design/. Record changes to architectural decisions in decisions.md before code changes; split into ADRs when appropriate. Experiment outputs should later live in evidence/ (outside docs/) with reproducible manifests; do not create empty placeholder folders. Keep status explicit: proposed, documented, mocked, verified, or unsupported. No completed checkboxes without evidence.
