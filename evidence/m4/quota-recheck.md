# M4.3 — Durable synthetic quota recheck evidence

Status (2026-12-05): implementation prepared, 13 new cases, actual CI pending. Previous M4.2 suite 254/254. PR #19 extends head 603e5bd720b9c997720722192144e64b352a58ab.

Reproduce on POSIX with Git and Python >=3.11:

    python -m unittest discover -s tests -p test_quota_recheck.py -v
    python -m unittest discover -s tests -v

Cases cover fresh all-window allow and atomic native candidate; multi-window reset and limiting-only hint; stale/partial observation; bounded attempts across restart; abandoned probe timeout; retry-after/deadline; fatal failure and asserted verified support; policy/scope and ordinary bypass fences; rollback/cancel; v2 upgrade; corrupt check. Actual CI result required before marking verification passed. No actual provider read, scheduler or model call.
