# M5.1 — Shared discovery and capability evidence

Status (2026-12-05): implementation prepared; 13 new cases, actual CI pending. Previous M4 suite 285/285. PR #19 merged at 82d22b6371de26e5bc7b6a4845ece3d291387161.

Reproduce on POSIX with Git and Python >=3.11:

    python -m unittest discover -s tests -p test_adapters.py -v
    python -m unittest discover -s tests -v

Cases cover three fake targets, documented vs verified declaration, no execution authority, explicit mode selection, distinct native/reactive requirements, native coordination, six exact environment fields, freshness/expiry, mocked/real segregation, malformed evidence and profile, stable typed discovery and manual-only advisory. No provider transport, account, real support verification, model calls or scheduling. Actual CI required before offline verification claim.
