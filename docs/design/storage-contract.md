# Durable store contract v1 (M1.3)

Implemented offline only. SQLite is the authoritative local state store; no scheduler or provider is invoked by this module.

## Data model

| Table | Role |
| --- | --- |
| tasks | Current typed snapshot, revision, SHA-256 digest; primary key (task_id, generation) |
| grants | Unique, consumed request/transfer approval reference and owning generation |
| journal | Per-revision register/event/prepare/bind metadata, receipt references, payload and resulting-state digests |
| bindings | Immutable execution-binding history; unique binding ID and task/generation/epoch |
| checkpoints | Immutable typed portable checkpoint metadata and content fingerprint |
| wakes | Unique, non-reusable wake identity, expected revision/epoch/binding, due time and retirement revision |
| transfers | Unique intent ID and approval reference, typed intent payload/fingerprint and prepared/bound/aborted status |

Exactly one pending wake and one prepared transfer per task generation are enforced by partial unique indexes. An initial task must be generation one. A later generation requires a terminal predecessor and fresh grant. This is a local database guarantee, not exclusive ownership of a real host process.

## Write boundary

Use OfflineTaskStore.register/apply/prepare/bind, never a raw snapshot-update operation. Each write begins an IMMEDIATE transaction, reads and validates the current task, computes its candidate using the lifecycle/portability rules, writes related records, updates the snapshot with revision CAS, appends a journal row, validates the resulting state, then commits. Failures roll the complete write back. A checkpoint and its wake are atomic; source fencing, transfer intent and wake retirement are atomic; binding destination and marking the intent bound are atomic. A rejected/replayed event is not recorded as a successful transition.

Wake due_at is UTC epoch seconds, at or after the waiting state's timestamp and strictly before the global expiry. WAKE must match the active reference and be due, with positive quota evidence as required by the reducer. Retired wake IDs cannot be reused. Pending wake is a stored intent, not evidence that an external job was registered. Cancellation/transfer invalidates the intent in the same transaction. Scheduler reconciliation, lease acquisition/fencing at the host and external job cancellation belong to M4.

## Serialization and integrity

codec.py implements bounded typed JSON (1 MiB UTF-8; bounded collection/reference lengths; nonnegative signed 64-bit integer range). Unknown or missing fields, duplicate JSON keys, invalid enum/version, coerced booleans/integers and invalid task-state combinations are rejected. Encode validates the roundtrip. The SQLite application_id and schema version identify the database; unknown versions or unrelated nonempty databases are rejected without migration. SQLite WAL, synchronous FULL, foreign keys and quick_check are used. Current reads check snapshot and journal head digests, related checkpoint, grant, binding, transfer and wake consistency; history reads check contiguous revisions and payload digests. These are consistency and accidental-corruption checks, not signed/auditable proof against a malicious database owner or a full historical event replay. On detected corruption fail closed; do not reset, overwrite or repair automatically. Schema migration, backup/restore and retention tooling are future work.

## Security and operational boundary

Require an owner-only local POSIX state directory and private regular database/sidecar files; reject direct symlinks, hardlinks and unsafe file permissions. Keep runtime state outside version control. No raw prompts, transcripts, secrets or credential export are required; only opaque references and permitted metadata. The current store accepts **trusted synthetic ingress only**. An approval or receipt string, checkpoint digest or quota flag is not authenticated user consent, real artifact verification, proof of source quiescence or launch permission. M1.4/M1.5 must keep the offline fake-host interface isolated; M4/M5 must authenticate evidence and implement actual process/workspace ownership, and M7 must harden platform-specific permissions, paths, state retention and recovery. POSIX/Linux verified locally; other OSes and Python 3.11/3.12 remain unverified. No live integration claim.

See [M1.3 evidence](../../evidence/m1/storage.md) and [lifecycle contract](lifecycle-contract.md).

M1.5 adds existing-only store opening and a consistent simulation inspection transaction for the local operator; see [operator contract](operator-contract.md). No schema change.

## M4.2 schema extension

SQLite user_version 2 adds the same-database lease table with unique session digest and task/generation primary key. Version 1 is upgraded transactionally without rewriting existing task/wake/journal payloads. Prior v1 readers reject the new schema. Wire contracts remain version 1. See [lease contract](lease-contract.md).

## M4.3 schema extension

SQLite user_version 3 adds quota_checks, one row per managed task generation while waiting. It binds the current checkpoint, immutable synthetic policy, claimed probe count and pending lease/probe in typed JSON with a digest. v1/v2 upgrade transactionally to v3 without rewriting existing snapshots, leases or history. A deferral preserves check history; cancellation, issue or other exit from WAITING clears the row. Older schema readers reject v3. See [quota recheck](quota-recheck-contract.md).
