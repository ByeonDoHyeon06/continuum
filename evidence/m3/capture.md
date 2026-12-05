# M3.2 — Shared-workspace capture and durable evidence

Date: 2026-12-05. Local Python 3.13.5 Linux, standard library and local Git. PR #18 was open at da1472c61cc5d24ecd926579bc97d3d9d7011fbe; changes extend its branch. All Git test mutations/commits are confined to newly created disposable test fixtures. No actual provider, user repository, inference or scheduler.

Reproduce:

    python -m unittest discover -s tests -p test_capture.py -v
    python -m unittest discover -s tests -q

Observed: existing 183/183 tests passed (11.482 s); final 194/194 passed (12.095 s), including 11 new capture tests. Local suite duration is not a checkpoint latency benchmark.

| New verification | Result |
| --- | --- |
| Actual staged/unstaged different bytes, deleted tracked file and untracked binary, stable Git status and HEAD | Pass |
| Atomic evidence-bearing checkpoint, close/reopen, exact binding and criteria, verify actual workspace and reject changed bytes | Pass |
| Injected journal failure rolls back checkpoint, wake and task revision; retry succeeds | Pass |
| Capture journal tampering rejected even with recomputed row digest | Pass |
| Explicit permission, exact allowlist, traversal and secret-path exclusion | Pass |
| Symlink and hard link rejection | Pass |
| Assume-unchanged and skip-worktree rejection | Pass |
| Staged deletion and executable mode | Pass |
| Unsettled drain, missing criteria and expanded disclosure rejected | Pass |
| Legacy synthetic checkpoints remain distinguishable | Pass |
| Deadline and stale revision rejected | Pass |

Local tested Git blob SHA-1:
- continuum/capture.py: b66f625a5db4e04390ede66afa69512e05a73450
- continuum/drain.py: 5ab09fcfc69cb62bd6120658e9fe027194271d9e
- continuum/store.py: dd53b5a0cc02361513ef53a183785ce09551a9f5
- tests/test_capture.py: c66400e304a698201f26535b130b9a4bc5ca7f3c

Limitations: hashes/metadata only, not recoverable independent file bytes; shared trusted Git workspace and caller-held quiescence, no untrusted repo sandbox or generic secret scanner, no authenticated real tool/test/host evidence, no automatic verification on legacy resume/transfer, no live checkpoint cost or true power-loss benchmark. Fault injection is transaction exception rollback, not process/power loss. No release gate passed. See [contract](../../docs/design/capture-contract.md).
