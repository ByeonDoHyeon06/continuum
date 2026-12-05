# M1.3 — Durable store evidence

Date: 2026-12-05. Local Linux, Python 3.13.5, standard-library sqlite3. Offline synthetic data only. No provider session, model turn or scheduler operation.

## Reproduction

From repository root:

    python -m unittest discover -s tests -v

Result: **35/35 unittest methods passed** (21 existing lifecycle/portability regression; 14 new store tests), 0 failures, 0 errors. Latest run: 0.925 seconds in this environment (test-suite timing, not a runtime benchmark).

| New coverage | Result |
| --- | --- |
| Strict JSON roundtrip and malformed/missing/unknown/duplicate/type/version/size rejection | Pass |
| Reopen WAITING and RESUMING state; due-time guard, terminal rejection, journal continuity | Pass |
| Checkpoint + wake write failure rolls back all rows, including injected journal failure | Pass |
| Checkpoint digest, scope and source-owner mismatch | Pass |
| Retired wake ID reuse rejection and cancellation | Pass |
| Prepared and bound transfer survive reopen; old owner rejected; receipt lineage retained | Pass |
| Cancel pending transfer and prevent binding | Pass |
| Duplicate intent and approval reference rejection; fresh approval not consumed by failed write | Pass |
| Injected prepare/bind journal failures roll back ownership and records | Pass |
| Competing independent SQLite connections for same revision: one wins, one rejects | Pass |
| New generation requires terminal predecessor and new grant | Pass |
| Child process exits with uncommitted writes; prior state survives reopen | Pass |
| Corrupt wake due time, checkpoint, journal history and snapshot rejected | Pass |
| Unsupported schema version, unsafe directory and direct database symlink rejected | Pass |

## Published source identity

| Path | Git blob SHA |
| --- | --- |
| continuum/codec.py | 128629f997887d4f0bf631e1d985a6fc799947de |
| continuum/store.py | 4ae543e35f3689b670c6796de0f7df0553a4633a |
| tests/test_store.py | 2b26f9cd26605e6cdc97cf8233a92ee41d6d598e |

All three GitHub blobs matched local tested sources. Existing lifecycle and portability files/tests matched the merged baseline.

## Limits

The tests use temporary local SQLite databases, synthetic receipts and explicit simulated event times. They do not prove actual host/process exclusivity, authenticated approvals, real checkpoint artifacts, clock trust, disk power-loss durability, OS-level scheduling, cross-host coordination, tamper-proof history or long-duration performance. No real-provider verification. Schema v1 rejects unsupported versions; no migration/repair implementation yet. Linux/Python 3.13.5 only; CI and other OS/interpreter coverage remain pending.
