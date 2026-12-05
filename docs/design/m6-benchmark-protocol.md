# M6.1 — Preregistered offline comparison protocol v1

Status: input panel and scoring plan reviewed and merged via PR #26; comparative results recorded separately in [M6.2 evidence](../../evidence/m6/comparison.md). Scope: [offline disposition](m6-offline-disposition.md). Original M6 live criteria in [evaluation](evaluation.md) remain unchanged.

## Frozen inputs

`experiments/m6/fixtures.py` defines 8 workload strata × 12 new fixed seeds (20261260–20261271) × 3 rollback sensitivity settings (0, 2, 5 operations) = 288 matched cases, 5 arms per case = 1,440 planned evaluations. This is a balanced engineering stress panel, not a random sample from real usage; twelve underlying traces per stratum provide scenario diversity, three redo levels are correlated sensitivity cases, not independent replicates. No predictor training or parameter search. Prior M2 train/holdout results stay disclosed and are not reused as fresh evidence.

| Stratum | Purpose |
| --- | --- |
| short-clear | No interruption expected, unnecessary management |
| long-steady | Repeated quota windows |
| burst | Actual operation exceeds estimate |
| delayed | Stale active observation |
| shared | Competing wall-time account demand |
| overlap | Independently timed quota windows |
| missing | Missing and dropped telemetry/rechecks |
| near-finish | Small task near reserve threshold |

Same input objects, exact required operations, estimates, initial limits, wall-time competing load and resets for all arms. The simulator alone sees true budget/future input; no lookahead by policy. Operations are abstract, not actual coding/writing quality. Wall tick 10 seconds; 400 ticks max, 24 interruption events max. Use M2.6c simulator semantics unless an explicit documented correction is required before results. Replay all cases, no exclusions or replacement seeds. Generate the SHA-256 per-case manifest before comparing; keep it with raw per-case output in M6.2. A protocol change after observing results creates a new version and must retain the original results.

## Baselines

| Arm | Definition |
| --- | --- |
| manual-reactive | M2 reactive behavior with fixed six extra wall ticks before first recheck of each forced recovery; no normal polling. Model of a human delay only; implement in M6.2. |
| reactive (B) | Existing M2.6c reactive, no active polling, same bounded recheck and recovery, loss limited to case redo |
| native-zero-loss | Existing optimistic control: no rollback loss, otherwise same reactive recheck/recovery; not a measured native product |
| fixed-15 (C) | Existing provisional offline fixed 15% reserve with handoff and operation cost; not production adoption |
| adaptive | Existing adaptive candidate, diagnostic secondary comparison only; no tuning |

Manual delay is an arbitrary sensitivity assumption, not measured human response; time continues and competing demand/reset applies while waiting. All arms share recovery cost, horizon and safety guards as applicable; no policy receives future actual cost. Any implementation discrepancy must be documented and corrected before evaluating, or invalidate the run. No context ETA promotion; prior negative results preserved.

## Primary endpoint and predeclared screen

Primary comparison C vs B: proportion of all 288 matched cases with at least one forced interruption. Practical benefit: at least 10 percentage points reduction (integer test: 100*(B forced-case count - C forced-case count) >= 10*288). Count every terminal status, not only successful cases. Primary panel is also reported separately for each redo and stratum; no p-value or population CI from correlated synthetic scenarios.

All following safeguards required simultaneously for a synthetic GO-to-further-investigation only: C completion count >= B; total lost operations <= B; C capped elapsed sum <= 1.05 × B (noncompleted cases charged full 4000 simulated seconds, completed actual elapsed); zero critical invariant failures in separate fault suite. Compare every arm and report absolute counts, paired completion discordance, forced counts and affected cases, pauses, unknown stops, polls, rework, deadlines/blocks, cycle limit, capped elapsed, completed-pair elapsed, per-window work/management consumption separately in native units. Report unnecessary pauses for cases where matched B completed without forced interruption as a proxy only. Do not pool percentages with request counts; model management cost is not actual tokens. Report subgroup regressions even when overall screen passes. No result can prove 99% reliability, 1% live overhead, human quality non-inferiority or production adoption.

## Fault and quality gates

M6.2 separately reruns actual offline contract suites for durable crash/lease/fencing, stale wake, quota mismatch, unknown coverage, cancellation, ambiguous effect, source still running, artifact drift/tamper and exact request/configuration. Use existing test_fault_injection, test_end_to_end, test_lease, test_quota_recheck, test_host_lifecycle, test_transfer_conformance, test_capture, test_reconciliation, test_adapters and full suite. Any failure blocks screen; the simulator is not a substitute for these checks. Keep transfer evidence distinct from same-session comparisons. For synthetic correctness, require every reported completion to match all required abstract operations, bounded budget, valid outcome and no critical fault regression. No semantic quality scores imputed. Actual M6.3 blind quality rubric (suggested 2/100 non-inferiority margin), sample size/power, model tokens, CPU, p95 latency and overhead measurements must be separately preregistered with real matched workloads and authorization.

Reproduce input manifest: `python3 -m experiments.m6.fixtures`. M6.1 tests validate panel balance, exact matching, determinism and stressor presence. M6.2 must commit raw rows, aggregate, manifest, source revision, reproducibility commands, limitations and decision; completed, see evidence. A NO-GO means retain evidence and reassess native/manual delegation, not change threshold until it passes.
