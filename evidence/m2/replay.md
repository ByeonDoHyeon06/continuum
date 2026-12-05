# M2.4 — First-interruption replay baseline

Date: 2026-12-05. Local Linux/Python 3.13.5, standard library. No provider or model calls. Reproduce with python -m continuum.replay and python -m unittest discover -s tests -q.

99/99 tests passed (88 regression + 11 replay). 12 named scenarios and 120 seeded stress traces, five policies each: 660 distinct trace/policy runs. A separate timed compare of all 660 rows under tracemalloc took approximately 0.594 s and 332535 bytes peak traced Python allocations in this environment. This is replay-only timing/memory, not live observer CPU/RSS/latency or a product performance claim. Raw aggregate counts and pause totals are in [replay-baseline.json](replay-baseline.json).

## Generated stress traces (120 each)

| Policy | Completed | Safe pause | Forced | Unknown | Hindsight unnecessary pauses | Useful operations | Poll attempts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Reactive | 9 | 0 | 111 | 0 | 0 | 707 | 0 |
| Fixed 5% | 7 | 52 | 49 | 12 | 1 | 639 | 584 |
| Fixed 10% | 6 | 67 | 36 | 11 | 2 | 601 | 558 |
| Fixed 15% | 5 | 82 | 23 | 10 | 3 | 553 | 522 |
| Adaptive | 4 | 81 | 24 | 11 | 4 | 510 | 482 |

## Named scenarios (12 each)

| Policy | Completed | Safe pause | Forced | Unknown | Hindsight unnecessary pauses | Useful operations |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Reactive | 4 | 0 | 8 | 0 | 0 | 125 |
| Fixed 5% | 2 | 6 | 2 | 2 | 0 | 99 |
| Fixed 10% | 2 | 7 | 1 | 2 | 0 | 95 |
| Fixed 15% | 1 | 8 | 1 | 2 | 1 | 90 |
| Adaptive | 2 | 7 | 1 | 2 | 0 | 81 |

## Negative results and diagnostic examples

- Adaptive is not an improvement over fixed 15% on this generated set: 24 vs 23 forced, 4 vs 3 unnecessary pauses, 510 vs 553 useful operations, 11 vs 10 unknown. Mean short-window remainder after safe pause is 2067/81 = 25.52 percentage points vs 1857/82 = 22.65. These are separate conditional means over different paused subsets, not matched per-task savings; requests are reported separately.
- Shared-account fixture: adaptive safe-pause after 4 completed operations vs fixed 15% after 11; both avoid forced interruption. A large external usage burst raises the empirical margin and can trigger an unnecessarily early stop relative to the fixed policy. The hindsight unnecessary-pause metric is narrower than this early-stop effect.
- Delayed fixture: adaptive pauses after 13 operations, fixed 10%/15% after 16, fixed 5% forces after 16. Missing-window and dropped-update fixtures stop managed policies with UNKNOWN while the reactive path completes; do not hide these costs.
- Underestimated-operation fixture: all five policies force after one operation. The reserve is not a guarantee.
- Bounded-finish fixture: adaptive and fixed 5%/10% finish; fixed 15% pauses before the final operation. A conservative fixed floor can also lose utility.

M2.5 should compare changes against the retained fixed and original adaptive baselines and report held-out results. Do not claim improvement or tune defaults merely to fit these data.

## New test coverage

Matched safe pause and charge accounting, insufficient handoff budget and operation underestimation, no future actual-cost leakage, missing/stale and regressed observations, external demand and overlapping resets, bounded finish, bounded polling, hindsight classification and separate units, deterministic generated suite and outcome accounting, invalid trace/policy rejection.

Tested source Git blob IDs:
- continuum/replay.py: c72d7eb91344554100c61b14681d40564e7716f0
- tests/test_replay.py: 5a419f4da62813800b7257309b85acdd941811d0

Limits: synthetic, first-stop only. No actual checkpoint, resume, elapsed task completion, quality, provider reads, production observer cost, or live scheduler. No validation of real provider telemetry or claims of supported platforms. The live telemetry gate and M2.5 remain open. See [protocol](../../docs/design/replay-contract.md).
