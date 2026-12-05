# M5.3a — Offline Codex → Claude Code transfer conformance

Status: offline CI verified (329/329 on two runs), PR #21 merged; no live transfer.

The M5 offline disposition authorizes mock conformance and test design only.
Keep the existing captured-checkpoint transfer guard intact. Two deliberately
separate fixture paths exercise existing contracts:

- Actual disposable Git workspace with staged and unstaged bytes: durable M3
  capture, exact original request/scope/criteria, reviewed packet digest,
  revalidation of the dirty worktree, rejection of artifact/packet tampering
  and rejection of transfer even when review and artifacts match.
- Pure synthetic M1 store/simulation transfer: explicit approval, exact
  destination envelope, fresh ownership epoch, retired source wake, persisted
  intent and destination binding after reopen, same request and global budget,
  cancellation and blocked ambiguous outcome. No provider process exists.

M5.2 and M5.3 discovery remain advisory. Matching fixture host labels do not
establish host identity or quiescence. The two paths are not a composed real
transfer and their synthetic references do not prove external stop, write
exclusion, authorization, session creation or launch receipts.

## Future live acceptance design (not executed)

After E-M0-02/M2, M3 safe pause and M4 real same-session Codex resume, and
verified Claude capabilities, use an authorized disposable same-host Git
workspace. Capture actual staged/unstaged and allowlisted untracked bytes.
Verify exact source termination/native-resume fence, fresh destination
authorization, intent persistence before destination creation, supported
new-session receipt and identity, revalidated artifact bytes before any write,
and original criteria with independent final artifact verification. Inject
source concurrency, cancellation before/after intent, process death before/after
destination creation, ambiguous launch, stale callbacks and tampering. Observe
actual process/host evidence and ensure no duplicate writer or effect. No
blind retry or implicit rollback. Test direction-specific behavior only.

Reproduce offline: python3 -m unittest discover -s tests -p 'test_transfer_conformance.py' -v
and python3 -m unittest discover -s tests -v. See [evidence](../../evidence/m5/transfer-conformance.md). M5.4 offline
preparation follows reviewed acceptance; no real capability is claimed.
