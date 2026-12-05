# M5.4 — Gemini CLI offline adapter

Status: offline fixtures verified (338/338 on two CI runs), PR #22 merged. No installed CLI or account access.

Sources reviewed 2026-12-05: [CLI reference](https://geminicli.com/docs/cli/cli-reference/), [session management](https://geminicli.com/docs/cli/session-management/), [hook reference](https://geminicli.com/docs/hooks/reference/), [hook performance](https://geminicli.com/docs/hooks/best-practices/), [quota and pricing](https://geminicli.com/docs/resources/quota-and-pricing/), [configuration](https://geminicli.com/docs/reference/configuration/).

Exact session ID resume is documented. This fixture subset accepts only a canonical UUID, not latest, index, or shorthand. Plan interactive argv with no new prompt, model, permission, or configuration override; the existing fixed continuation signal is not dispatched. The UUID restriction is local conservative policy, not a claim about all Gemini versions. Caller-supplied effective configuration digest, exclusive idle, settled effects and absent retry are assertions, not proof. Session deletion/retention, native retry, model fallback and billing configuration must be checked on an actual authorized host before live resume.

Bounded JSON hook fixtures report SessionStart(resume), SessionEnd, BeforeTool, AfterTool and AfterAgent; reject foreign session/cwd/transcript and malformed inputs. No tool effect correlation or safe stop inferred. AfterAgent retry and best-effort SessionEnd are not completion or quiescence. Only digest and advisory signal leave the parser. No raw prompt, tool arguments or output persist.

Hooks are synchronous in the agent loop; avoid model and per-token hooks. No hook registration or measured overhead: future installed-host test must compare matched runs, hook counts, median and p95 latency, CPU and added inference tokens. Never block or modify requests for monitoring. Public /stats provides usage diagnostics, not a verified machine-readable full-window quota contract. Do not parse human text or infer remaining capacity; quota eligibility stays unknown. No actual account, model fallback, paid credits, execution or native coordination.

Reproduce: python3 -m unittest discover -s tests -p test_gemini_adapter.py -v; full suite via python3 -m unittest discover -s tests -v. See [evidence](../../evidence/m5/gemini-adapter.md). M5.5 follows review; all original live gates remain open.
