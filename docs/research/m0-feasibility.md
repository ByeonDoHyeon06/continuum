# M0 — Provider feasibility and experiment protocol

Date: 2026-12-05. Evidence levels: documented (official documentation), offline (synthetic fixture), verified (actual host execution). None of the providers are verified in this phase.

## Capability investigation

| Capability | Codex | Claude Code | Gemini CLI | Hosted chat |
| --- | --- | --- | --- | --- |
| Quota observation without inference | Documented app-server account/rateLimits/read; account-wide and provider scope matters | Documented statusline JSON exposes five_hour and seven_day, optional spend fields; no model tokens for local script | /stats model documented; supported machine-readable quota/reset interface not established | Not established |
| Safe stop | App-server interruption documented at platform level; safe tool-boundary semantics unverified | Pre/PostToolUse hook controls documented; safe drain/handoff unverified | Hook flow control documented; abort is not a graceful handoff | Not established |
| Exact session recovery | thread/resume documented; attachment to arbitrary GUI session not established | --resume with exact session ID documented | --resume with exact session ID documented | Not established |
| Completion | Goal optional; turn completion alone insufficient | Hook completion signals are not original task completion proof | Agent lifecycle signals alone insufficient | Not established |
| Scheduler coexistence | Native goal/automation behavior must be verified | Native continuation behavior must be verified by version | Native continuation behavior must be verified | Not established |

Sources (accessed 2026-12-05; document claims, not tested versions):
- https://learn.chatgpt.com/docs/app-server — account, thread and turn protocol; verify against installed binary schema.
- https://developers.openai.com/blog/codex-as-a-platform — managed client and interruption capability.
- https://developers.openai.com/cookbook/examples/codex/using_goals_in_codex — optional goal control.
- https://code.claude.com/docs/en/statusline — rate-limit JSON and update cadence; may be absent or stale. Statusline callbacks are not a continuous account monitor.
- https://code.claude.com/docs/en/hooks — hook stop controls; avoid prompt/agent hooks for routine monitoring.
- https://code.claude.com/docs/en/how-claude-code-works — exact session ID and compaction behavior.
- https://geminicli.com/docs/hooks/reference/ — hook input, output, and abort semantics.
- https://geminicli.com/docs/resources/quota-and-pricing/ and https://geminicli.com/docs/cli/session-management/ — quota display and session restore.

## Competitor baseline

The following are public descriptions only; no source-code audit or comparative execution performed.
- https://github.com/yuga-hashimoto/agent-auto-resume — reactive reset-based resume candidate.
- https://github.com/raysonmeng/agent-quota-guard — directly overlapping proactive checkpoint/resume candidate.
- https://github.com/agent-layer-mcp/usage-guard — predictive reserve and no-downgrade candidate.
- https://github.com/openai/codex/issues/42182 — proactive planning request with PoC; not evidence of native support.

Compare against the strongest supported native/reactive AND proactive alternative, not an artificially weak baseline. Distinguishing claims require measured results.

## Offline experiment E-M0-01

Synthetic Codex app-server response and Claude statusline payload normalization; deliberately no Gemini parser until a supported machine-readable contract is identified. The spike is in experiments/m0. It outputs numeric allowlisted fields, records unrecognized quota fields and never decides eligibility. It is not an observer, scheduler or product implementation.

Result: 14 assertions passed using the same pure JS functions in the execution harness. The Node CLI wrapper and actual agent binaries were not executed in that harness. Environment inventory separately found Python 3.13.5, Node v22.16.0, Git 2.47.3; codex, claude, gemini and rustc were not found on PATH. Direct GitHub network access from the local container was unavailable. No credentials read, no provider inference, no real quota consumed. Reproduce with the commands in experiments/m0/README.md. Coverage intentionally incomplete; no production guarantee.

## Live experiment E-M0-02

[Phase A evidence](../../evidence/live/phase-a/report.md) records one real read under step 1. The observation gate remains open and steps 2–4 of this integrated probe are pending. The [split live gate proposal](../design/live-validation-gates.md) defines separately authorized execution-only experiments with injected triggers.

Use an explicitly authorized local host with an already signed-in agent and disposable workspace. Record OS, CLI version, authentication mode (never token), schema/version, and sanitized evidence. Do not target a live user session or repository.

1. Read quota/reset via the official surface without inference. Record source, observation time, window units, additional limits, freshness and absent fields. Stop if unsupported.
2. Start a synthetic task only under explicit provider-budget authorization (maximum 2 model turns per provider for initial probe; stop if cost cannot be bounded). Confirm exact session identity/configuration and observable safe tool boundary. Do not intentionally exhaust a real account quota.
3. Simulate reserve trigger with injected test policy; attempt cooperative stop, capture checkpoint, and resume the same session only if verified safe. Check no duplicate launch, no extra permissions, no model change and no unexpected mutation.
4. Test cancellation and stale wake with a fake scheduler; no persistent OS jobs or unattended live triggers in this probe.
5. Record success/failure separately for each capability. If an actual host cannot safely stop, classify reactive/manual and redesign; do not substitute hard process kill for safe pause.

## Stack shortlist

Node/TypeScript: natural JSON/event-driven I/O and provider ecosystem; Node dependency, packaging overhead. Python: stdlib SQLite/subprocess and low dependency burden; async and cross-platform packaging require testing. Rust: strong typed state and low resource overhead; build/distribution complexity and slower iteration. Select using measured startup, idle CPU/memory, durable transaction behavior and installation ergonomics. Node is used only for this offline spike; product stack remains open. Prefer a controller-owned session as the first reference integration, not unsupported attachment to an existing UI. Candidate first adapter: Codex app-server (documented protocol), subject to E-M0-02. Claude statusline is an independent low-inference observation candidate. No final selection yet.

## M0 disposition

Continue feasibility, not release: offline evidence is positive for parsing known data; live quota freshness, safe pause, native scheduler arbitration and exact resume are still unverified. The M0 exit gate remains open. Before M1, complete E-M0-02 or explicitly document a justified redesign/no-go and select the runtime using evidence. Follow the benchmark design in ../design/evaluation.md, adding the strongest practical proactive baseline alongside native/reactive controls.

## Follow-up disposition

[E-M0-03 and proposed M0 offline exit](m0-disposition.md) records the later read-only protocol spike, local runtime evidence and revised sequencing. The original live E-M0-02 is not executed or waived.
