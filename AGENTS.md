# Continuum — Contributor instructions

This repository is currently in M0 feasibility; offline experiment code is allowed, product runtime gates remain open.

1. Read [docs/roadmap.md](docs/roadmap.md) and [docs/README.md](docs/README.md).
2. Identify the first incomplete milestone and its relevant plan. Complete that milestone's next authorized task; do not infer permission to begin a later milestone.
3. Read only the relevant design contracts; the roadmap tracks status, milestone plans define deliverables and gates, and design documents define cross-cutting invariants.
4. Do not mark a capability implemented or a gate passed without reproducible evidence. Distinguish mocked behavior, documented support, and real provider validation.
5. The baseline is approved. Work on authorized M0 feasibility experiments first; do not start M1 product code before M0 exit gates are met or an explicit redesign is recorded. Do not create background jobs or run live quota-consuming experiments without authorization.
6. Never silently change model/reasoning settings, approval boundaries, task scope, or account. Do not bypass provider limits.
7. Prefer small reviewable changes and record architectural changes before implementing them. Add evidence references and update the roadmap only when appropriate.
8. Public-facing claims must match the tested environment and measured results. No arbitrary code-size limit; justify complexity against user-facing performance, correctness and maintainability.
