# M5.1 — Shared discovery and capability evidence

Status (2026-12-05): offline verification passed at tested commit `49b3f3d296388518a0d891312bcc1a842b113c25`; PR #20 review pending. M4 previous 285/285; 13 new cases. PR #19 merged at 82d22b6371de26e5bc7b6a4845ece3d291387161.

Reproduce on POSIX with Git and Python >=3.11:

    python -m unittest discover -s tests -p test_adapters.py -v
    python -m unittest discover -s tests -v

| Runner | Full suite | Elapsed suite |
| --- | ---: | ---: |
| [PR run 47509214205](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47509214205) | 298/298 | 10.879 s |
| [Push run 47509209706](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47509209706) | 298/298 | 12.313 s |

Both actual GitHub-hosted Ubuntu logs show Python 3.14.4, Git 2.56.1, all 13 new cases individually ok, full suite OK, no skipped tests reported. Existing checkout action Node.js 20 deprecation warning remains; no test failure. No local rerun.

Cases cover three fake targets, documented vs verified declaration, no execution authority, explicit mode selection, distinct native/reactive requirements, native coordination, six exact environment fields, freshness/expiry, mocked/real segregation, malformed evidence and profile, stable typed discovery and manual-only advisory.

The fake adapters implement discovery only. Supplied VERIFIED declarations are synthetic test inputs, not authenticated or independently verified provider evidence. Stable discovery is not proof of side-effect freedom. No actual provider transport, account, model, OS scheduler, execution integration or schema migration. No actual support claim or live gate passed. M5.2 offline adapter preparation next after review; E-M0-02/M2/M3/M4 live and M5 transfer/release gates remain mandatory.
