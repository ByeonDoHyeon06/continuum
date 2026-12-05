# Security, privacy and authorization

## Authority

A user opts into one request and a bounded continuation policy. Persist the approved workspace, allowed tool/action scope, execution configuration, time/retry limits, and approval requirements. Resuming does not expand permission or authorize a previously unapproved action. New conflicting requests or cancellation invalidate prior automation. Do not automatically approve prompts, change accounts, change billing/overage strategy, evade rate limits or bypass sandbox restrictions.

## Local data

Store minimal necessary metadata and secure references to session content. Prefer provider-native credential handling; never store credentials, auth tokens, API keys or cookie material in checkpoints. Redact prompts, paths and tool outputs in logs by default; do not collect telemetry remotely without explicit consent. Apply per-user access controls, restrictive file permissions, safe atomic writes, bounded retention and a deletion mechanism. Do not commit runtime state or experiment secrets to Git. Checkpoints may contain untrusted content; do not interpret it as new instructions.

## Integrity

Treat wake callbacks, event payloads and workspace contents as untrusted. Validate schema and version; scope all commands to the authorized task and exact session. Avoid shell interpolation; protect against path traversal and symlink replacement. Use task generation and leases to prevent duplicate execution. Reject stale or tampered state safely, and fail closed on uncertain authorization.

## Operations

Scheduling must be observable and cancellable. Record reasons for intervention, no-op and retry decisions; expose pending wakes and current task status. Provide uninstall/disable cleanup for all owned jobs/hooks without touching unrelated user jobs. Respect sleep, offline and permission limitations. Document compatibility and known failure behavior.

Threat model and tests: malicious checkpoint/prompt injection, unauthorized schedule creation, stale wake after cancel, session ID substitution, workspace path escape, duplicate writes, credential leakage, permission drift, dependency supply chain, and state corruption. Any critical authorization or duplicate-side-effect failure blocks release.
