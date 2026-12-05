# Continuum — Contributor instructions

PR #3 accepted the M0 offline disposition. M1 offline Core and operator gate passed and merged via PR #13; M2 offline integration review is recorded in docs/design/m2-offline-disposition.md; PR #17 merged; M3.1–M3.4 synthetic drain, capture, handoff and restart reconciliation are implemented and tested. M3.5 offline fault injection passed on two GitHub-hosted Linux runs (231/231 each); PR #18 merged; M3 offline review accepted. M4.1 offline pull scheduler verified on two CI runs (241/241 each); M4.2 offline durable lease and one-shot launch candidate verified on two CI runs (254/254 each); M4.3 durable synthetic quota recheck verified on two CI runs (267/267 each); M4.4 synthetic host lifecycle verified on two CI runs (281/281 each); M4.5 offline end-to-end trials next after review; live M3/M4 gates remain open. Real-provider gates remain open.

1. Read [docs/roadmap.md](docs/roadmap.md) and [docs/README.md](docs/README.md).
2. Identify the first incomplete milestone and its relevant plan. Complete that milestone's next authorized task; do not infer permission to begin a later milestone.
3. Read only the relevant design contracts; the roadmap tracks status, milestone plans define deliverables and gates, and design documents define cross-cutting invariants.
4. Do not mark a capability implemented or a gate passed without reproducible evidence. Distinguish mocked behavior, documented support, and real provider validation.
5. The M0 disposition is an accepted redesign; M1/M2 can proceed offline. The M2.7d disposition permits reviewed M3/M4 synthetic work in order after PR #17 merge. Live E-M0-02 and M2 telemetry/policy gates remain mandatory before actual proactive operation and M4 live exit. Do not create background jobs or run live quota-consuming experiments without authorization.
6. Never silently change model/reasoning settings, approval boundaries, task scope, or account. Do not bypass provider limits.
7. Prefer small reviewable changes and record architectural changes before implementing them. Add evidence references and update the roadmap only when appropriate.
8. Public-facing claims must match the tested environment and measured results. No arbitrary code-size limit; justify complexity against user-facing performance, correctness and maintainability.
