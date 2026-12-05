# Security, privacy and authorization

## Authority

A user opts into one request and a bounded continuation policy. Persist the approved workspace, allowed tool/action scope, execution configuration, time/retry limits, and approval requirements. Resuming does not expand permission or authorize a previously unapproved action. New conflicting requests or cancellation invalidate prior automation. Do not automatically approve prompts, change providers/accounts, change billing/overage strategy, evade rate limits or bypass sandbox restrictions.

An explicit transfer requires user-approved destination provider/account, settings, permitted data disclosure, workspace and bounded remaining budget. Destination permission must be freshly granted, never inherited from the source, and cannot silently expand original authority. Agent-supplied text is not approval. Fence source ownership only after confirmed quiescence; no simultaneous writers, native wake or old completion receipts. Uncertain execution blocks unattended activity.

## Local data

Store minimal necessary metadata and secure references to session content. Prefer provider-native credential handling; never store credentials, auth tokens, API keys or cookie material in checkpoints. Redact prompts, paths and tool outputs in logs by default; do not collect telemetry remotely without explicit consent. Apply per-user access controls, restrictive file permissions, safe atomic writes, bounded retention and a deletion mechanism. Do not commit runtime state or experiment secrets to Git. Transfer payloads are allowlisted, minimized and integrity-checked; do not export credentials, native transcripts, ignored files or unrelated workspace data by default. External provider disclosure is separate from local storage permission. Checkpoints may contain untrusted content; do not interpret it as new instructions.

## Integrity

Treat wake callbacks, event payloads and workspace contents as untrusted. Validate schema and version; scope all commands to the authorized task and exact session. Avoid shell interpolation; protect against path traversal and symlink replacement. Use task generation and leases to prevent duplicate execution. Reject stale or tampered state safely, and fail closed on uncertain authorization.

## Operations

Scheduling must be observable and cancellable. Record reasons for intervention, no-op and retry decisions; expose pending wakes and current task status. Provide uninstall/disable cleanup for all owned jobs/hooks without touching unrelated user jobs. Respect sleep, offline and permission limitations. Document compatibility and known failure behavior.

Threat model and tests: malicious checkpoint/prompt injection, unauthorized schedule creation, stale wake after cancel, session ID substitution, workspace path escape, duplicate writes, credential leakage, permission drift, dependency supply chain, and state corruption. Any critical authorization or duplicate-side-effect failure blocks release.
