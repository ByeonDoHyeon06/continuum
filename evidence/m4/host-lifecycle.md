# M4.4 — Synthetic host lifecycle evidence

Status (2026-12-05): implementation prepared; 14 new cases; CI pending. Previous M4.3 suite 267/267. PR #19 extends 6ea2eddd9af47cce2f43d390c2a693f1754aba6d.

Reproduce on POSIX with Git and Python >=3.11:

    python -m unittest discover -s tests -p test_host_lifecycle.py -v
    python -m unittest discover -s tests -v

Cases cover durable sleep/reopen, interrupted probe accounting, hold bypass, authority, active native session, workspace drift, explicit intervention, issued ambiguity on restart, authorization expiry and cancel, final probe budget, stale event/cancel, exact completion criteria, rollback and permission change. Actual CI output is required before verification passes. No OS event detection, real process or provider calls.
