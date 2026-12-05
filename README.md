# Continuum

**Preserve the task. Respect the limit. Protect the quality.**

Continuum is a proposed provider-neutral Agent Skill and execution-control runtime for AI agents. It aims to reserve enough usage capacity for a deliberate handoff before quota exhaustion, then resume the same authorized task when capacity returns.

Unlike a retry loop, Continuum is designed to manage the entire lifecycle of one request: observe, predict, checkpoint, wait, resume, verify, and stop.

- Provider-neutral core; native capabilities where available.
- No extra model inference for normal quota monitoring.
- No automatic model downgrade, weaker reasoning, skipped verification, or quota circumvention.
- Explicit opt-in, immutable task scope, and cancellation-aware scheduling.
- Quality and measured performance take precedence over source size.

**Status:** documentation baseline; no implementation or compatibility claim has been validated.

## Documentation

- [Documentation index](docs/README.md)
- [Development roadmap](docs/roadmap.md)
- [Product specification](docs/design/product.md)
- [Architecture](docs/design/architecture.md)
- [Evaluation and release criteria](docs/design/evaluation.md)

Initial targets are Codex, Claude Code and Gemini CLI. ChatGPT and other hosted interfaces are research targets subject to their supported integration surfaces. See the [compatibility policy](docs/design/compatibility.md).
