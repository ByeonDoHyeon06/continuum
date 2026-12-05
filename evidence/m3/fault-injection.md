# M3.5 — Process fault injection

Status (2026-12-05): harness and CI verification prepared; execution pending. Do not count these cases as passed until a real runner result has been reviewed.

Reproduce from a fresh checkout on POSIX with Git and Python >=3.11:

    python -m unittest discover -s tests -p test_fault_injection.py -v
    python -m unittest discover -s tests -v

Ten new cases are defined, including six dedicated child-process SIGKILL tests (before/after commit for capture, wake, and launch confirmation), competing processes for one wake, stale cancellation, quota surprise and a small capture/reconciliation timing sample. Each kill requires its specific boundary marker and the expected signal return code. Inspect committed task/wake/checkpoint evidence, workspace immutability, original request and binding, and database integrity after reopen. See [protocol](../../docs/design/fault-injection-contract.md).

The current assistant runtime has no complete repository checkout and GitHub direct clone fails DNS resolution. The full suite and new process tests have not been executed here. The PR workflow runs the full suite on a GitHub-hosted Ubuntu runner with read-only contents permissions; review the run, full test count, failures/skips and printed timing sample before advancing. Previous M3.4 evidence records 221 tests; it is not a new verification result.

The harness targets only disposable fixture processes and fake host reports. It cannot establish real provider safety, physical power-loss durability, trusted external operation outcomes or quality. No live gate or release is passed.
