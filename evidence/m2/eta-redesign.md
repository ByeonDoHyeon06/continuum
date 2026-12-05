# M2.6a — Dual-time prediction experiment

Date: 2026-12-05. Local Linux/Python 3.13.5, Python standard library. No real user history, model calls, provider requests or background jobs.

Reproduce:

    python -m unittest discover -s tests -q
    python -m continuum.replay
    python -m continuum.eta_experiment

115/115 unit tests passed (106 existing + 9 new; 6.326 seconds local run). The 660-run M2.4 baseline output remains byte-identical despite the opt-in replay hook. New tests cover censored conditional estimates, dedup/replacement, bounded history, unit-preserving rate/horizon, reset/correction, operation guard, multiple windows, explicit opt-in and positive near-finish path, deterministic comparison.

## Experiment

Independent synthetic archive seed 20261207: 240 duration records per profile (quick/standard/deep/generic), 960 total, with roughly one fifth censored by design. Each named type is assigned before duration sampling, not inferred from actual future task length. Test seed 20261208: 240 typed cases, 80 per named type. Generic stress seed 20261209: 240 additional cases using the earlier generator family without a type signal. Six policies per case, 2,880 first-interruption runs. No holdout outcomes used to choose threshold. Fixed-15% is the comparator and fallback for ETA; original adaptive remains a separate control. The gate is unchanged from M2.5. All outcomes and pause totals in [eta-redesign.json](eta-redesign.json).

| Suite / policy | Complete | Pause | Forced | Unknown | Unnecessary pauses | Useful work |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Typed / fixed 15% | 31 | 139 | 41 | 29 | 25 | 1480 |
| Typed / original adaptive | 16 | 167 | 34 | 23 | 41 | 1245 |
| Typed / ETA | 31 | 139 | 41 | 29 | 25 | 1480 |
| Generic / fixed 15% | 13 | 129 | 49 | 49 | 8 | 1180 |
| Generic / original adaptive | 8 | 145 | 46 | 41 | 14 | 1024 |
| Generic / ETA | 13 | 129 | 49 | 49 | 8 | 1180 |

Both ETA gates fail: zero overrides on these 480 traces. Of 302 DRAIN reconsiderations, 112 lacked a usable quota horizon, 129 failed the next-operation guard, 61 had lower empirical completion fraction below 90%. Thus the conservative policy does not improve on its fallback. An intentionally bounded positive-path fixture verifies that the advisor can complete a short task that fixed reserve would pause, not evidence of practical advantage.

Descriptive forecast check at elapsed 30 seconds and horizon 60 seconds, against known synthetic planned task durations (not actual task completions under quota):

| Profile | Archive empirical interval | Held-out duration within horizon |
| --- | --- | --- |
| Quick | 167/240 to 109/120 (69.6–90.8%) | 67/80 (83.75%) |
| Standard | 0 to 3/40 (0–7.5%) | 0/80 |
| Deep | 0 to 1/20 (0–5%) | 0/80 |

This demonstrates a type signal in the deliberately constructed synthetic family, not real personalization, individual calibration or an independent generalization claim. The first-stop experiment omits post-resume history, actual quota reads and multi-cycle recovery. Actual handoff costs and operation estimates are not validated. No runtime overhead claim for the new ETA layer; profiling remains a follow-up.

Local file Git hashes:
- continuum/eta.py c4e88e3d25a504ea4fafeec612ab2233b214ed5c
- continuum/eta_experiment.py d52c58af3b61b9bd93b9597eba2030129437a7a4
- continuum/replay.py 4d040c7a15f07a2dde057604cb029f17bd7e14b5
- tests/test_eta.py 3ec19cb503c7c0a62ef975c9799dcf83f6179484
- evidence/m2/eta-redesign.json ea644c1f81c41f0258a6ff790cdb7521acec48ea

Disposition: retain the existing defaults and the experimental ETA layer separately; M2.6b/c and M2 real telemetry gate remain open. Do not tune against the disclosed holdout as if fresh. See [ETA contract](../../docs/design/eta-contract.md).
