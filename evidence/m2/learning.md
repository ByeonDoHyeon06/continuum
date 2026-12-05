# M2.7b — Local synthetic learning journal verification

Date: 2026-12-05. Linux/Python 3.13.5 standard library SQLite. PR #17 was open at 2905bb0d2191808bdecfb621132b5092ba521300; this work extends it without merging. No provider request, actual user history, model call, scheduler or execution-state change.

Reproduce:
    python -m unittest discover -s tests -p test_learning.py -v
    python -m unittest discover -s tests -q

Observed: 144 prior tests passed; final 157/157 passed (13 new, full suite 6.871 s). Dedicated suite 13/13 in 0.086 s; suite duration is not runtime storage/observer profiling.

| New verification | Outcome |
| --- | --- |
| Store/enrollment opt-in and opaque synthetic IDs | Pass |
| Exact rational observation persistence, close/reopen and censored forecast linkage | Pass |
| Pending/observed completion and terminal fence | Pass |
| Active time excludes pause time; censored duration history | Pass |
| Revision and profile fences across two connections | Pass |
| Forecast adjacency, incomplete observation and reason validation | Pass |
| Measurement watermark across pause/resume | Pass |
| Task generation and profile isolation | Pass |
| Confirmed cascade delete and terminal-only retention cutoff | Pass |
| Corruption/version and unsafe file/symlink rejection | Pass |
| Strict native units and non-mocked observation rejection | Pass |
| Foreign observation profile digest rejected | Pass |
| Actual existing synthetic ShadowReport round trip | Pass |

Example fixture: start at 10, observation/forecast at 20 (10 active seconds), pause at 22 (12 active seconds), resume at 100 (still 12 active seconds), complete at 110 (22 active seconds). The earlier forecast stays censored at 2 additional active seconds; the duration export contains one completed sample of 22 active seconds, not 100 wall seconds or two separate samples. A different test uses the actual existing inspect_shadow function and persists its report.

Local tested Git blob SHA-1:
- continuum/learning.py: 286801d5e6ac65a7c49d172781c214f5bd38eee1
- tests/test_learning.py: 5dae8ba555679939856cf672c0aae622f3ca5463

Limits: synthetic caller assertions, no verified actual completion or phase metadata; no automatic learning integration, live collection, encryption, secure physical erasure, real workload profiling or migration. Forecasts do not establish causal counterfactual success; training/operation-cost provenance is incomplete. Journal validation on append requires bounded history scanning and needs profiling before live use. E-M0-02 and M2 exit remain open. See [contract](../../docs/design/learning-contract.md).
