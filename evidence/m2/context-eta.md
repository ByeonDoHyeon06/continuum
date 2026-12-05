# M2.6b — Phase-conditioned joint ETA experiment

Date: 2026-12-05. Local Linux/Python 3.13.5, standard library only. No model calls, user data, actual provider or scheduler.

Reproduce:
    python -m unittest discover -s tests -q
    python -m continuum.context_experiment

125/125 tests passed (115 prior regression + 10 context ETA tests), 6.247 seconds in local environment. M2.4 replay output remains byte-identical. New experiment output reproduced byte-identically in two runs.

Synthetic archive: 900 tasks, 2,595 observed phase records, independent censoring of roughly 10% of tasks by construction; the two evaluation sets have 240 traces each, six policies each, for 2,880 matched trace/policy runs. One matched-distribution and one shifted verification-duration suite. Archive seed 20261210, evaluation seeds 20261211 and 20261212. All outcome categories, modeled polling and per-unit pause totals are recorded in [context-eta.json](context-eta.json). Thresholds: 80% empirical joint fit and 90th percentile positive next-operation error, minimum cohort evidence as documented. These choices are experimental rather than calibrated from real user history.

| Suite / policy | Complete | Safe pause | Forced | Unknown | Unnecessary pause | Useful operations |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Matched / fixed 15% | 55 | 134 | 27 | 24 | 37 | 1645 |
| Matched / original adaptive | 25 | 174 | 21 | 20 | 68 | 1362 |
| Matched / context ETA | 60 | 129 | 27 | 24 | 32 | 1656 |
| Shifted / fixed 15% | 45 | 147 | 20 | 28 | 37 | 1700 |
| Shifted / original adaptive | 18 | 177 | 23 | 22 | 69 | 1370 |
| Shifted / context ETA | 47 | 145 | 20 | 28 | 35 | 1707 |

Aggregate descriptive comparison against fixed 15%: uninterrupted completions 100 -> 107; safe pauses 281 -> 274; forced 47 -> 47; unknown 52 -> 52; unnecessary pauses 74 -> 67; useful operations 3345 -> 3363 (+0.54%). The same gate as M2.5 returns false on both suites (requires no regressions and >=5% useful work improvement or >=10% fewer forced stops). This does not establish real-world noninferiority or a statistically significant improvement.

Advisor outcomes across both suites: 17 joint-completion-likely overrides, 69 below threshold, 61 lag-risk-unavailable, 161 next-operation-risk, 8 insufficient-phase-history. The previous M2.6a model used different synthetic cases; do not treat cross-suite results as a matched comparison.

New tests cover positive joint-fit path, censored records, phase exit and self exclusion, all-window joint costs, reset cap, next-operation risk, stale/partial telemetry, insufficient/foreign/invalid data, record dedup and deterministic phase-labelled scenarios. The simulation explicitly gives the advisor current phase events; actual host phase inference and trustworthy cost estimates do not yet exist. This is a static archive with synthetic censoring and step durations, not production user learning. First-stop replay omits rework, post-stop quota rechecks, real completion latency and quality. No default change; both screening gates remain open. See [contract](../../docs/design/context-eta-contract.md).

Local Git blob SHA-1:
- continuum/context_eta.py: 0393b2cd397bb0afb20404ea12b17157f841e324
- continuum/context_experiment.py: dae46d35e81d48bca005b353e070a9e6e9ddb2ab
- tests/test_context_eta.py: 6a438ea6f24d7b897228672c2a90d2b7f3ba1634
- evidence/m2/context-eta.json: ea8550ea872cfbaba6e4e5774f08b751ff8cbb2a
