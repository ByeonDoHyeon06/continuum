# M4.2 — Offline lease verification

Status (2026-12-05): implementation and 13 new test cases prepared; CI pending. Previous M4.1 suite 241/241.

Reproduce on POSIX with Git and Python >=3.11:

    python -m unittest discover -s tests -p test_lease.py -v
    python -m unittest discover -s tests -v

Tests cover restart and one-shot issuance, pre-issue expiry, issued ambiguity, exact synthetic receipt, quota unknown, active native session report, workspace drift, deferral/cancel fences, independent concurrent SQLite connections, atomic rollback, v1 upgrade, corrupt lease and invalid callback claims. No actual provider, model, OS scheduler or user workspace. Await actual CI logs before claiming verification.
