# M2.5 — Reserve calibration results (NO-GO)

Date: 2026-12-05. Linux/Python 3.13.5; standard library. No actual provider, model calls or external scheduler.

## Reproduce

From repository root:

    python -m unittest discover -s tests -q
    python -m continuum.replay
    python -m continuum.calibration --compact
    python -m continuum.calibration --profile

The original 660-run baseline was reproduced byte-for-byte (Git blob 68e8b587968fdb62e0d833183560617b3c76e904). Final 106/106 tests passed, 99 regressions plus 7 calibration tests (6.149 s local suite time, not a performance benchmark). Training 120 generated traces, seed 20261205; 72 configurations x 120 = 8,640 grid runs. Independent holdout 240 generated traces, seed 20261206, evaluated only after training selection. Also 12 named diagnostic scenarios. Original comparison and additional post-hoc fixed-threshold sensitivity retained. Reproducible compact grid data: [calibration-grid.json](calibration-grid.json), with grid_columns describing all grid_rows including native-unit pause totals.

## Calibration gate

The initial practical gate was chosen before running the grid: no worse forced/unknown/unnecessary stops, completions or useful operations versus fixed 15%, and >=5% more useful work or >=10% fewer forced stops. It is an engineering screen on synthetic counts, not a statistical claim.

Of 72 configurations: 44 have forced stops <= fixed 15%, 24 have useful work >= fixed 15%, only 2 meet both weak inequalities, and zero meet the full gate. Forced-stop count ranges 11–37; useful operations range 452–606. Safety-first diagnostic selection (not acceptance): cold fraction 20%, quantile 90%, minimum intervals 3, horizon 20 s. Train gate false; holdout gate false.

| Training (120 traces) | Completed | Paused | Forced | Unknown | Unnecessary pauses | Work |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed 15% | 5 | 82 | 23 | 10 | 3 | 553 |
| Original adaptive | 4 | 81 | 24 | 11 | 4 | 510 |
| Diagnostic | 4 | 97 | 11 | 8 | 4 | 467 |

| Holdout (240 traces) | Completed | Paused | Forced | Unknown | Unnecessary pauses | Work | Polls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Reactive | 28 | 0 | 212 | 0 | 0 | 1519 | 0 |
| Fixed 5% | 22 | 104 | 75 | 39 | 3 | 1266 | 1179 |
| Fixed 10% | 20 | 135 | 48 | 37 | 5 | 1187 | 1126 |
| Fixed 15% | 17 | 155 | 33 | 35 | 8 | 1096 | 1062 |
| Original adaptive | 9 | 168 | 31 | 32 | 16 | 955 | 934 |
| Diagnostic | 9 | 184 | 17 | 30 | 16 | 862 | 880 |

Diagnostic versus fixed 15%: 48.5% fewer forced interruptions, 21.4% fewer useful operations; twice as many hindsight unnecessary pauses. Mean remaining short allowance after safe pause (conditional on different paused subsets) is 5495/184 = 29.86 percentage points versus 3714/155 = 23.96; long allowance is 67395/184 = 366.28 requests vs 46659/155 = 301.03 requests. These are not matched savings or permanently wasted quota; do not mix native units. More pauses consume more modeled checkpoint budget. All categories are reported; unknown is not success.

## Post-hoc sensitivity (not part of selection)

| Holdout policy | Forced | Unknown | Unnecessary pauses | Completed | Useful operations |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed 20% equivalent | 22 | 32 | 11 | 14 | 964 |
| Diagnostic adaptive | 17 | 30 | 16 | 9 | 862 |
| Fixed 25% equivalent | 12 | 30 | 14 | 11 | 821 |

Higher fixed reserve can achieve similar or lower forced-stop counts at a cost in utility; no clear adaptive advantage. The original 12 named cases also do not justify adoption (diagnostic 1 forced, 8 paused, 2 unknown, 1 complete, 85 operations vs fixed 15% 1/8/2/1/90). Held-out outcomes are now observed; use a new independent seed/set for the next redesign. No default was changed.

## Resource measurements

Raw measurements: [observer-profile.json](observer-profile.json). Warmed 64 samples; separate timed and traced passes.

| Windows / iterations | Operation | Mean CPU per iteration | Peak traced allocation after warmup |
| --- | --- | ---: | ---: |
| 2 / 500 | Poll claim + construct/ingest | 0.0095 ms | 70,944 bytes |
| 2 / 500 | Claim/ingest + evaluate | 0.4668 ms | 66,736 bytes |
| 64 / 100 | Poll claim + construct/ingest | 0.2120 ms | 1,177,256 bytes |
| 64 / 100 | Claim/ingest + evaluate | 24.7988 ms | 1,186,056 bytes |

Local synthetic microbenchmark; peak tracemalloc excludes allocations before tracing, not total heap/RSS. Measurements include sample generation, Python arithmetic and history scanning, not real I/O, resident daemon overhead or latency/CPU under live usage. Single measured pass per mode; no statistical confidence interval or production cost claim. Policy evaluation scales materially with window inventory/history; optimize only with measured needs and no semantic drift.

## Verification identities

- continuum/calibration.py: ed6d32940057f13b3b534ed98fe7ea15e7068f22
- tests/test_calibration.py: cd245902362e33a30762f98812919099c4b4a820
- evidence/m2/calibration-grid.json: f7312bf0b05d77f0f87ac9b58104c8ab09989e1e
- evidence/m2/observer-profile.json: 21d5a2d2ec6852d27b0b1003b0ed6231617f7d2c

Limitations: same simplified first-stop generator family (not real provider distribution), exact known synthetic handoff costs, discrete full resets, no post-stop M2.3 episode in this replay, actual artifact capture, multi-cycle task completion, human approval, real model quality, live telemetry or scheduling. The no-go applies to this tested configuration family, not to all possible adaptive policies. M2 stays open; redesign or explicit fallback decision and real-source gate remain. See [calibration contract](../../docs/design/calibration-contract.md).
