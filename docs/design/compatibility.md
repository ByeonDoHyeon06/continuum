# Platform compatibility and evidence policy

Review date: 2026-12-05. This is a feasibility matrix, not a supported-platform claim. An Agent Skill format does not grant host-level control by itself.

| Environment | Relevant documented capability | Critical unknown / test |
| --- | --- | --- |
| Codex CLI / App Server | Programmatic threads, turns, events; native Goals and resume | Quota freshness, safe boundary control and attaching to an existing UI session; native auto-resume interaction |
| Claude Code | Skills, hooks and session continuation | Reliable quota/reset signal without model calls, cooperative pause, native limit continuation behavior and coexistence |
| Gemini CLI | Hooks, session resume by ID, quota information | Machine-readable quota/reset source, safe interruption semantics, noninteractive resume behavior |
| ChatGPT hosted | Research target | Supported quota visibility, task/session control, scheduler permissions and ability to use the skill in the chosen surface |
| Claude/Gemini hosted | Research target | Same capability gaps; no assumption of CLI feature parity |
| API-backed custom agents | Potential extension | API quota semantics, host adapter and persistence; API keys are not subscription quotas |

Sources (official, reviewed for design inputs; actual versions and authentication modes require PoC):
- [Codex as a platform](https://developers.openai.com/blog/codex-as-a-platform)
- [Codex Goals](https://developers.openai.com/cookbook/examples/codex/using_goals_in_codex)
- [Claude Code overview](https://code.claude.com/docs/en/overview)
- [Claude Code session behavior](https://code.claude.com/docs/en/how-claude-code-works)
- [Gemini CLI hooks](https://geminicli.com/docs/hooks/reference/)
- [Gemini CLI session management](https://geminicli.com/docs/cli/session-management/)
- [Gemini CLI quota and pricing](https://geminicli.com/docs/resources/quota-and-pricing/)

## Capability negotiation

Capabilities are granular: observe quota, reset timestamp, event stream, safe boundary, cooperative pause, exact session resume, completion signal, scheduler, cancellation, native continuation, persisted execution settings. Distinguish documented, mocked, locally verified, unsupported and unknown. Record provider version, host, OS, auth mode, API surface and evidence date.

- Proactive managed: verified observation + safe pause + durable resume/scheduler.
- Native delegated: host supplies required semantics; controller does not duplicate its scheduler.
- Reactive: reliable exhausted-state/session recovery exists but proactive reserve cannot be supported.
- Manual: checkpoint only or instructions; no autonomous resume claim.

Different providers may support different modes. No UI scraping, private endpoint, credential extraction or hidden fallback as default. A compatibility decision must be tested against permission boundaries and applicable provider policies. Goals must remain optional so non-Codex hosts can implement the same core request contract. Do not use model provider substitution as a fallback. Track same-session resume and explicit transfer separately: source safe-stop/export, destination new-session/import, fresh authority and exclusive ownership must be verified per direction. First planned real path is Codex → Codex (M4), then Codex → Claude Code same-host transfer (M5), then Gemini. Cross-host and hosted interfaces remain research/deferred. See [task portability](task-portability.md).

## M0 investigation update

See [feasibility evidence](../research/m0-feasibility.md) for source-backed capability research, competitor baselines, offline parser assertions and pending live probes. No real provider has been verified.

## M2.7c diagnostic preparation

The [Python Codex read-only diagnostic](codex-telemetry-contract.md) handles documented multi-bucket responses and permission signals, with mock-child tests. Codex executable unavailable locally; no live capability has been verified. Reports cannot grant resume eligibility or enter the execution policy.

## M5.1 offline discovery contract

[Adapter contract](adapter-contract.md) defines typed environment-specific evidence, explicit mode assessment and shared discovery conformance. It does not authenticate evidence, grant live execution or claim any actual provider support. See [offline disposition](m5-offline-disposition.md). Existing compatibility matrix remains feasibility-only.

## M5.2 Codex reference preparation

[Codex offline adapter](codex-adapter-contract.md) provides documented-interface discovery and pure synthetic exact-thread request planning, bounded fixture response checks, Goal ownership guard and diagnostic quota parsing. No provider transport, authenticated receipt, verified safe boundary or full settings proof. No live support upgrade.

## M5.3 Claude reference preparation

[Claude offline adapter](claude-adapter-contract.md) parses bounded documented status-line and hook fixture subsets, reports missing/elapsed quota conservatively and distinguishes turn end, rate limit and native work conflict from safe pause or completion. Exact UUID interactive resume candidate preserves the supplied settings subset and rejects native continuation ambiguity. No live hook registration, transport, account, authenticated receipts or actual support upgrade.

## M5.4 Gemini CLI preparation

[Gemini offline adapter](gemini-adapter-contract.md) verifies only bounded hook fixtures and exact session planning; actual hook overhead, quota and safe pause remain unknown. See [evidence](../../evidence/m5/gemini-adapter.md).

## M5.5 hosted/API research

[Research and acceptance design](hosted-api-research.md) distinguishes consumer hosted surfaces (manual/native UI only, no Continuum orchestration) from independently authorized API-backed tasks (candidate integrations, deferred). No verified capability or new execution authority. Native scheduling and stream reconnection do not establish same-task safe resume.
