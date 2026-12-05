# M7 — Hardening and stable distribution

Status: planned. Depends on: M6.

## Work packages

- M7.1 — Security review and threat-model tests; validate data minimization, retention, state permissions, input validation and supply chain.
- M7.2 — Operational soak/fault tests, supported platform/version matrix, upgrade/migration and rollback behavior.
- M7.3 — Provide install, opt-in usage, status, cancel, explicit transfer approval/recovery, manual recovery, troubleshooting, uninstall and native coexistence guides.
- M7.4 — Set license (owner decision), packaging and release automation; verify clean installation, update and complete owned-job cleanup.
- M7.5 — Confirm performance and compatibility gates after hardening; publish release notes with limitations and evidence.

## Verification and gate

- [ ] No unresolved critical security or authorization issues; terminal and duplicate-effect invariants pass.
- [ ] Supported-mode matrix is reproducible and clear; unsupported cases fail safely; transfer support is direction- and host-specific, and data/authority approval limitations are documented.
- [ ] Installation and uninstall verified on declared OS versions; no orphan schedules or hooks.
- [ ] Versioned state upgrades and recovery paths tested; docs match implementation.
- [ ] M6 evidence remains valid and performance/quality goals are measured, not merely asserted.
- [ ] Owner approves license and stable release scope.

No stable release is implied by this plan. Contracts: [security](../design/security.md), [evaluation](../design/evaluation.md).
