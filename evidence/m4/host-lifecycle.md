# M4.4 — Synthetic host lifecycle evidence

Status (2026-12-05): offline verification passed at tested commit `774b969441a603e1b43690bbacfe61c51af8f476`; PR #19 remains open. M4.3 previous 267/267; M4.4 adds 14 tests.

Reproduce on POSIX with Git and Python >=3.11:

    python -m unittest discover -s tests -p test_host_lifecycle.py -v
    python -m unittest discover -s tests -v

| Runner | Full suite | Elapsed suite |
| --- | ---: | ---: |
| [PR run 47506256571](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47506256571) | 281/281 | 10.240 s |
| [Push run 47506252181](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47506252181) | 281/281 | 10.426 s |

Both actual GitHub-hosted Ubuntu job logs show Python 3.14.4, Git 2.56.1, all 14 new cases individually ok, full suite OK, no skipped tests reported. Existing checkout action Node.js 20 deprecation warning remains; no test failure. No local rerun. Suite duration is not runtime overhead.

Verified cases: sleep/reopen and overdue wake revalidation; interrupted probe count retention and old callback rejection; held wake deferral/recovery bypass guard; explicit authority assertion; active native session on return; actual disposable Git workspace drift; direct intervention; ambiguous issued candidate restart; authorization expiry and cancellation; exhausted final read budget; stale event rejection and cancellation; exact original criteria completion; transaction failure rollback; reported permission change before issue. No schema migration (v3 remains).

Host holds are journaled per task and driven by explicitly supplied synthetic events. A returning host is not automatically quota-eligible; a fresh probe remains mandatory on the managed path. Legacy mock paths remain distinct. No actual OS listener, real host inventory, external process stop, authentication or authority verification, global host lock or provider/model call. Local controller cannot run when its host is off. Cancellation and blocking invalidate local state but cannot revoke a command already externalized to a real provider. M4.5 composed offline multi-cycle trials next; verified real same-session Codex end-to-end and all original live/release gates remain open.
