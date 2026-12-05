# Continuum

**Preserve the task. Respect the limit. Protect the quality.**

Continuum is a proposed provider-neutral Agent Skill and execution-control runtime for AI agents. It aims to reserve enough usage capacity for a deliberate handoff before quota exhaustion, then resume the same authorized task when capacity returns.

A second planned capability is explicit cross-provider task transfer: same request, a new user-approved execution binding and a verified portable checkpoint. Automatic same-session resume never changes provider/model; cross-provider transfer is not a quota fallback.

Unlike a retry loop, Continuum is designed to manage the entire lifecycle of one request: observe, predict, checkpoint, wait, resume, verify, and stop.

- Provider-neutral core; native capabilities where available.
- No extra model inference for normal quota monitoring.
- No automatic model downgrade, weaker reasoning, skipped verification, or quota circumvention.
- Explicit opt-in, immutable task scope, and cancellation-aware scheduling.
- Quality and measured performance take precedence over source size.

**Status:** M1 offline Core implementation in progress. Request/execution contracts, lifecycle reducer, explicit transfer candidate transitions and SQLite durable storage are locally tested (35/35 offline tests). Real provider integration, actual transfer and autonomous resume are not implemented or validated. See [storage contract](docs/design/storage-contract.md). See [lifecycle contract](docs/design/lifecycle-contract.md) and [M0 disposition](docs/research/m0-disposition.md).

## Documentation

- [Documentation index](docs/README.md)
- [Development roadmap](docs/roadmap.md)
- [Product specification](docs/design/product.md)
- [Architecture](docs/design/architecture.md)
- [Task portability (planned)](docs/design/task-portability.md)
- [Evaluation and release criteria](docs/design/evaluation.md)

Initial targets are Codex, Claude Code and Gemini CLI. ChatGPT and other hosted interfaces are research targets subject to their supported integration surfaces. See the [compatibility policy](docs/design/compatibility.md).
