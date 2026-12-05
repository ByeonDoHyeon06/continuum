# Reserve calibration and no-go disposition (M2.5)

Status: offline calibration performed; no replacement policy accepted. Real telemetry, host integration and the M2 exit gate remain open.

## Experimental protocol

Reproduce the M2.4 baseline before tuning. The training set is its 120 generated traces (seed 20261205). The grid is 3 cold-start fractions (10/15/20%), 3 empirical quantiles (50/75/90%), 4 forecast horizons (5/10/20/30 seconds), and 2 minimum history counts (3/5 intervals): 72 configurations and 8,640 candidate runs. The existing defaults and fixed 5/10/15% baselines are preserved.

The synthetic acceptance criterion was defined in code before running the initial grid: relative to fixed 15%, no increase in forced stops, unknown stops or hindsight unnecessary pauses, no decrease in completions or useful operations, and either at least 5% more useful operations or at least 10% fewer forced stops. These are proposed practical screening criteria, not a statistical noninferiority test. Rank qualifying configurations by forced, unknown, unnecessary pauses, then completions and work (descending), using stable iteration order for ties. If none qualifies, select a diagnostic only by the same safety-first rank; it is not an adoption candidate.

After selecting solely on training, evaluate that configuration and unchanged baselines on 240 new generated traces (seed 20261206). Apply the same gate once; do not tune against the holdout. The original 12 named scenarios are diagnostic, not independent evidence. Additional fixed 20% and 25% equivalents were added after the initial results for sensitivity analysis only, using the cold-start branch exclusively (255 minimum intervals exceeds the bounded history). They do not select parameters or determine the original gate. The holdout is now disclosed and must not be reused as an untouched test set for a new candidate.

## Resource profiling

Profile the observation claim/ingest path separately from observation plus existing adaptive evaluation, after warming a full 64-sample history. Test 2 windows x 500 iterations and 64 windows x 100 iterations using injected synthetic timestamps. Measure process CPU and wall time in one untraced pass, and peak traced Python allocations in another pass. Allocations traced after warmup exclude previously allocated live objects and are not process RSS or total resident memory. The loop includes synthetic sample construction; this is not a provider I/O, idle process, end-to-end latency or model token benchmark.

## Result and disposition

Zero of 72 configurations pass the training gate; the diagnostic also fails held-out validation. Its 20% cold-start floor, 90th percentile, three intervals and 20-second forecast are not new defaults. On holdout, it reduces forced stops from fixed 15%'s 33 to 17, but completes fewer operations (862 vs 1,096), doubles hindsight unnecessary pauses (16 vs 8), and has fewer uninterrupted completions (9 vs 17). Fixed 20/25 sensitivity illustrates the same safety/utility tradeoff with a simpler policy. No demonstrated adaptive advantage warrants adoption.

Keep reserve.py and the original replay baseline unchanged; retain all grid metrics and profiling results. The local profiling cost rises materially with window count; investigate incremental rate statistics or bounded work per decision before any claim of low real operating overhead. Do not infer real-world probabilities or time savings from these synthetic first-interruption traces.

Owner authorized M2.6 redesign on 2026-12-05. The [dual-time ETA experiment](eta-contract.md) is in progress; M2.6a did not improve its fixed fallback. Next: continue to redesign the predictor (operation cost bounds and measurement-age versus future-risk separation, without assuming external consumption can be identified), or explicitly select a conservative fixed/native fallback for further offline engineering and revisit predictive value after verified telemetry. Any revised candidate needs a new untouched test set, a declared safety/utility gate and eventually matched multi-cycle task continuation with real checkpoint cost, rework, final quality and observer resource measurements. Do not loosen the task scope, model configuration, reasoning or verification guarantees to fit quota. Final policy adoption and E-M0-02/M2 live telemetry verification remain outstanding; no M3 or release gate is silently passed.

See [calibration evidence](../../evidence/m2/calibration.md), [raw grid](../../evidence/m2/calibration-grid.json), [profile](../../evidence/m2/observer-profile.json) and [replay protocol](replay-contract.md).
