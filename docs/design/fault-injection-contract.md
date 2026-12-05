# M3.5 — Process interruption fault-injection protocol

Status: test harness prepared; execution evidence required before offline exit.

Exercise the real SQLite and trusted disposable Git workspace implementations with fake provider assertions. A dedicated Python child opens a fixture database and performs one capture, wake, or launch-confirmation transition. Kill only that child with SIGKILL after the journal write but before transaction commit, or after the public operation returns (commit complete). Emit a stage marker first; the parent requires the marker and signal exit, then opens a fresh store. Do not infer the intended crash point from a generic failure or a timeout.

Check both sides of the transaction: before commit the original exact snapshot, journal, checkpoint count and live wake must remain unchanged; after commit the new revision and all related rows must be present together. The wake may only be consumed once. A committed RESUMING state with unknown host launch must block, not launch again. A confirmed synthetic existing launch can transition to RUNNING without incrementing the attempt again. A crash during that confirmation has a consistent pre/post state; subsequent recovery is conservative.

Additional cases: competing processes with the same expected revision, canceled task with stale wake candidate, and quota loss before wake vs uncertainty after wake. Inspect actual workspace HEAD/status/bytes before and after, preserving the original request and execution binding. No live provider calls, scheduler, user repository or credentials. Test children have bounded waits; clean up any child after timeout. No fault injection in production code.

Collect checkpoint and reconciliation wall times for a small deterministic fixture separately from correctness assertions; these are local elapsed costs including SQLite/Git work, not host capture latency or a service-level objective. Use a fresh checkout, record Python/Git version and full suite result. The PR test workflow is read-only, runs the standard library suite and requires no secrets or AI calls. It is not the Continuum scheduler.

A successful harness is evidence of process termination on the tested OS/filesystem, not power-loss, hardware durability, authenticated host quiescence, real provider launch, native session fidelity, or independent artifact restoration. Actual adapter evidence and M2/E-M0-02 remain mandatory; M4 offline work is gated on reviewed M3 offline results. Do not mark a gate passed until actual test output is available.
