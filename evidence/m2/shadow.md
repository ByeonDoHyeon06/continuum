# M2.7a — Offline baseline/shadow separation

Date: 2026-12-05. Linux/Python 3.13.5. PR #16 merged at 76989e88611e98f8a84edbf84ed6445b8e3580b2. No provider, model call, scheduler or actual user-history collection.

Reproduce from repository root:

    python -m unittest discover -s tests -q
    python -m continuum.multicycle

Observed: 134/134 prior tests passed before changes; 144/144 final tests passed (134 prior + 10 new shadow/baseline tests), 6.633 seconds final local suite time. The existing multi-cycle aggregate output matched the previous local report byte-for-byte. No new superiority experiment or overhead claim.

| Verification | Result |
| --- | --- |
| Fixed threshold, configurable fraction, matching native units and complete costs | Pass |
| Missing/stale/partial/live-asserted observations and unknown capacity | Pass |
| Exhaustion precedence and explicit safe-boundary cost | Pass |
| Finish estimates do not bypass provisional fixed floor | Pass |
| Disabled shadow never evaluates baseline or predictor | Pass |
| Positive shadow result does not change baseline or observation history; report redacted | Pass |
| Non-DRAIN cases do not invoke predictor | Pass |
| Foreign profile and predictor exception isolated; no exception details | Pass |
| Non-fake scope not shadow-eligible | Pass |
| Insufficient cohort and malformed predictor result fail closed | Pass |

Local source Git blob SHA-1:
- continuum/baseline.py e489cc0f9270ffe70330394286b6a238874303e2
- continuum/shadow.py 11470bf91bc981353bc575f4d87fb52724503667
- tests/test_shadow.py 7e732254acdc317d13380a2f899756d3fce45e95

Host preflight: command -v codex returned no executable; Node v22.16.0 and Python 3.13.5 available. No live quota read was attempted, no login or credential access. The existing M0 read-only protocol probe is the next reference path on an explicitly authorized, signed-in host. Its earlier fake-child evidence is not current live verification.

Limitations: fixed 15% is a provisional offline comparator, not calibrated live safety policy; it does not include an age-dependent consumption margin, and synthetic operation costs are not verified. The shadow API is synchronous research diagnostics and not integrated into a controller or separate process; no durable collection, actual phase labels, authenticated user opt-in, or observed outcome correlation. Existing reserve/eligibility defaults and earlier evidence remain unchanged. M2 exit, E-M0-02, M3 and release gates remain open.
