# Synthetic quota trace replay (M2.4)

Status: implemented and tested locally; offline only. The aim is to discover failure modes and establish a reproducible comparison baseline, not to prove live superiority.

## Protocol

Replay a matched synthetic task and exogenous quota consumption against five policies: reactive (no proactive quota read), fixed 5%, 10%, 15%, and the current adaptive candidate. Every run starts with the same independent quota windows, initial allowances, task operations, external demand, measurement lag and missing/dropped update pattern. The three fixed policies and adaptive policy use the same observation buffer, freshness and coverage checks, per-operation cost estimates, known handoff cost and bounded-final-operation evidence. Fixed reserve is the larger of handoff cost and threshold times capacity. The reactive baseline does not attempt a proactive handoff.

At each discrete tick, reset applicable windows at their independently defined periods, charge exogenous demand, optionally deliver an observation (possibly delayed, missing, dropped or out of order), decide, then execute the operation if allowed. True state is private to the simulator; policy sees only observations and provided estimates. Actual operation consumption may differ from the estimate. A safe pause spends the modeled handoff allowance in every window. If any actual cost cannot be paid, record forced interruption. Observed exhaustion without a checkpoint also records forced interruption. Unknown telemetry terminates the managed replay as unknown, not as a safe pause or successful completion. Polling is bounded by the existing claim gate; no model calls, network, timer, or busy loop.

Each run terminates at the **first interruption, uncertainty stop, or completion**. It does not model actual restart, semantic task quality, partial side effects of failed operations, rework, time to full completion, billing, or the M2.3 recheck planner after the stop. Real resets can be rolling, partial or uncertain; replay uses simplified full periodic resets. Handoff cost is known and fixed in the simulator, which is optimistic. The stress generator deliberately creates adverse conditions and is not representative of any provider. No comparison against a verified native or competing product is implied.

## Outcome and reproducibility

Record status, useful operations completed before stop, modeled observation attempts, stop tick/time, separate per-window remaining allowance and modeled handoff charge. A hindsight unnecessary pause is a successful pause for which the matched reactive run completes every operation without a forced stop. This is a narrow proxy, not a live false-positive probability. Remaining allowance at pause is not necessarily permanently wasted or comparable across units. Report it separately by window and unit.

Run from the repository root:

    python -m unittest discover -s tests -q
    python -m continuum.replay

Twelve named scenarios and 120 seeded stress traces (seed 20261205) yield 660 policy runs. The fixtures and generator are versioned in continuum/replay.py. See [baseline evidence](../../evidence/m2/replay.md) and [raw aggregate report](../../evidence/m2/replay-baseline.json). To reproduce per-trace outcomes, call compare(tuple(fixtures()) + tuple(generated())). No thresholds were tuned against this baseline in M2.4.

## Calibration next

The current adaptive policy is not superior to the stronger fixed baseline on this suite. Examine sensitivity to bursts/shared-account usage, stale samples, overly long forecast horizon, cold-start behavior and inaccurate next-operation estimates. Predefine the optimization criteria and separate calibration and held-out seeds/scenarios. Report forced stops, unknowns, premature pauses, useful work and remaining allowance together; do not optimize a single metric at the expense of safety or quality. M2.5 must justify candidate changes on held-out traces and record observer resource costs with appropriate limitations. E-M0-02 and the M2 live telemetry gate remain mandatory. Later M6 requires matched real workload and native/competitive baselines.
