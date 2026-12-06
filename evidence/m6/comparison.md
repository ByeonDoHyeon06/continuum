# M6.2 — Frozen comparison results

Tested source commit `74696350d3f5fbe99c74626c1fd3869a449923d3`. Two GitHub-hosted offline runs completed successfully; 356/356 regression tests and all 1,440 evaluations passed execution/invariant checks on each. All 288 input hashes, 288 matched result rows and aggregate/subgroup results were identical across the two logs.

| Run | Regression suite | Suite elapsed |
| --- | ---: | ---: |
| [Push 47580452049](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47580452049) | 356/356 | 16.884 s |
| [PR 47580467494](https://github.com/ByeonDoHyeon06/continuum/actions/runs/47580467494) | 356/356 | 15.239 s |

Reproduce: `python3 -m unittest discover -s tests -v`, then `python3 -m experiments.m6.compare`. Input manifest canonical SHA-256: `cd72980fb0eb1bd860674327dd61823d98c23a2e520b79713ec885d0594e6185`. [Input hashes](input-manifest.json), [all raw rows](comparison-rows.jsonl), [aggregate and subgroup results](comparison-summary.json). Each row's arrays are ordered by the summary's arms and fields. The raw rows are exact parsed CI records; the manifest/summary are reconstructed from the emitted records.

| Arm | Completed | Forced cases | Forced events | Lost operations | Elapsed total (synthetic s) | Polls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| manual-reactive | 288 | 135 | 237 | 617 | 111830 | 402 |
| reactive | 288 | 135 | 233 | 600 | 110330 | 465 |
| native-zero-loss | 288 | 135 | 204 | 0 | 98250 | 414 |
| fixed-15 | 288 | 18 | 18 | 42 | 133820 | 7250 |
| adaptive | 288 | 9 | 9 | 21 | 180450 | 7401 |

## Preregistered decision: NO-GO

Fixed 15% vs reactive: forced cases 135 → 18 (46.875% → 6.25%, −40.625 percentage points); all completed; rework 600 → 42 (−93%); capped elapsed 110,330 → 133,820 (+21.29%, fails <=5% threshold). Offline fault suite passed. Numeric gate fails despite the primary benefit. All three rollback strata fail elapsed safeguard. Fixed had 102 unnecessary-pause cases by the preregistered proxy. Adaptive is secondary only: fewer forced cases but even higher elapsed. The idealized native control is fastest; not evidence about an actual native implementation.

| Stratum | Forced cases B → C | Capped elapsed B → C (s) |
| --- | --- | --- |
| short-clear | 0 → 0 | 1800 → 1800 |
| long-steady | 15 → 0 | 13850 → 16830 |
| burst | 36 → 9 | 23160 → 23250 |
| delayed | 3 → 0 | 9550 → 11610 |
| shared | 36 → 9 | 33200 → 36410 |
| overlap | 36 → 0 | 16140 → 17070 |
| missing | 9 → 0 | 11910 → 18210 |
| near-finish | 0 → 0 | 720 → 8640 |

Near-finish costs 8,640 vs 720 seconds (12×); missing-telemetry cases 18,210 vs 11,910; burst is close (23,250 vs 23,160). These are model-specific engineering signals, not live observations. No tuning, scope expansion, provider calls or change in production policy. All original live gates stay open. Review native delegation and evidence-backed opportunity to reduce premature pauses before further optimization; M6.3 onward requires separate disposition. The synthetic result does not establish actual model quality, token overhead, or reliability.
