# M4.5 — Composed offline multi-cycle evidence

Status (2026-12-05): four trials prepared, CI pending. Prior M4.4 verified 281/281. PR #19 extends 929b94fb7c9b894a9bb5eafae24a542a0e6f06c3.

Reproduce on POSIX with Git and Python >=3.11:

    python -m unittest discover -s tests -p test_end_to_end.py -v
    python -m unittest discover -s tests -v

Positive trial requires three quota-triggered checkpoint/resume cycles, six claimed quota probes, four deferrals (including hold/revalidation), three unique native candidates, twelve ledger rows, four total execution attempts and exact original request/binding/criteria. Independent reference bytes and parsed rows checked. Negative trials require blocking later-cycle workspace drift and an ambiguous issued candidate, and honoring cancellation during a later probe. No actual provider or model calls. Metrics are expected assertions until CI passes.

Real host validation and v0.2.0 gate remain open. No M5 or release authorized.
