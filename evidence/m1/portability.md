# M1.2a portability-ready lifecycle evidence

Date: 2026-12-05. Environment: local Linux, Python 3.13.5. Offline only.

Reproduce from repository root:

    python -m unittest discover -s tests -v

Result: 21/21 test methods passed (11 lifecycle regression, 10 portability). The original nine-state × thirteen-action matrix remains covered; TRANSFERRING-specific cancellation and old-owner rejection are covered separately (all thirteen actions, three ownership states). No live provider, model invocation, network operation, scheduler or database is used by these tests. The published Git blob IDs match the tested source:

| Path | Blob |
| --- | --- |
| continuum/lifecycle.py | d4d0dcae4d59664581d32927464e7f63ecc8d665 |
| continuum/portability.py | dd83434d8bab6e2e046c56642568ffbfc6797c0f |
| tests/test_lifecycle.py | 42a60e72399edc93eee1042de8dd5a9f877f0061 |
| tests/test_portability.py | abe03529d497bf9c3fb08492df1223ae4db11a68 |

Verified candidate behavior: original RequestContract identity and global attempt/expiry survive transfer; binding and epoch are separate; the source owner and wake are fenced before destination binding; exact-session wake cannot rebind; altered/expired approval, expanded action/disclosure scope, wrong destination, changed checkpoint digest and unresolved operations block; old owners cannot submit even current-revision events; cancel invalidates a pending intent; a consumed intent cannot be reused against the transitioned state.

Limitations: tests use synthetic receipts, quota readiness, hashes and approval references. No authenticating user interface, trusted evidence ingress, durable CAS, global transfer ID uniqueness, workspace lock, actual source quiescence, session creation, artifact capture/import or launch has been verified. The reducer and handoff functions return candidate states, not authorization to perform I/O. Real providers and supported model/OS versions remain unverified. M1.3 must persist full intent/receipt lineage and validate decoded state; M3 captures real artifact manifests; M4/M5 implement host-side safety and transfer orchestration. The Python 3.11 minimum remains untested here.
