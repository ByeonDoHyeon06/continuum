# Continuum — Contributor instructions

PR #3 accepted the M0 offline disposition. M1 offline Core and operator gate tests passed locally; after review/merge, M2 may proceed offline. Real-provider gates remain open.

1. Read [docs/roadmap.md](docs/roadmap.md) and [docs/README.md](docs/README.md).
2. Identify the first incomplete milestone and its relevant plan. Complete that milestone's next authorized task; do not infer permission to begin a later milestone.
3. Read only the relevant design contracts; the roadmap tracks status, milestone plans define deliverables and gates, and design documents define cross-cutting invariants.
4. Do not mark a capability implemented or a gate passed without reproducible evidence. Distinguish mocked behavior, documented support, and real provider validation.
5. The M0 disposition is an accepted redesign; M1/M2 can proceed offline. Live E-M0-02 remains mandatory before actual proactive operation and M4 exit. Do not create background jobs or run live quota-consuming experiments without authorization.
6. Never silently change model/reasoning settings, approval boundaries, task scope, or account. Do not bypass provider limits.
7. Prefer small reviewable changes and record architectural changes before implementing them. Add evidence references and update the roadmap only when appropriate.
8. Public-facing claims must match the tested environment and measured results. No arbitrary code-size limit; justify complexity against user-facing performance, correctness and maintainability.
