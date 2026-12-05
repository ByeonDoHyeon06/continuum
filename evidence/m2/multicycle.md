# M2.6c — Multi-cycle continuation and final ETA screening

Date: 2026-12-05. Linux/Python 3.13.5 local standard-library simulation. No model calls, actual user history, live quota, scheduler or provider operations.

Reproduce from repository root:

    python -m unittest discover -s tests -q
    python -m continuum.multicycle
    python -m continuum.multicycle --rows
    python -m continuum.multicycle --profile

134/134 tests passed (125 regression + 9 multi-cycle; 6.604 s local suite time). Aggregate replay was run twice with byte-identical output. 240 new tasks, 7 policies = 1,680 paired simulations. Every policy completes all 240 tasks in these synthetic suites; blocking/deadline/cycle-limit paths are exercised in unit tests. The prior first-stop code and policy defaults are untouched.

| Policy | Elapsed sum (s) | Wait (s) | Safe stops | Forced stops | Lost ops | Polls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ideal native, zero loss | 80610 | 45880 | 0 | 162 | 0 | 345 |
| Reactive, up to two lost ops | 86350 | 48020 | 0 | 171 | 342 | 366 |
| Fixed 5% | 90880 | 53030 | 160 | 79 | 158 | 3007 |
| Fixed 10% | 96360 | 58930 | 221 | 38 | 76 | 2981 |
| Fixed 15% | 101100 | 63590 | 259 | 21 | 42 | 3027 |
| Original adaptive | 139060 | 98790 | 413 | 13 | 26 | 3266 |
| Context ETA | 99640 | 62230 | 254 | 21 | 42 | 3017 |

Native-zero-loss is an idealized comparator, not an observed native product. Reactive controls trade more forced stops for shorter modeled elapsed time. The fixed and adaptive policies model proactive observation. All share the recheck planner.

| Suite | Fixed 15% elapsed (s) | Context ETA elapsed (s) | Reduction | Faster / slower / equal pairs | Screen |
| --- | ---: | ---: | ---: | --- | --- |
| Matched | 45660 | 44390 | 2.78% | 4 / 0 / 116 | Fail |
| Shifted | 55440 | 55250 | 0.34% | 6 / 0 / 114 | Fail |
| Combined | 101100 | 99640 | 1.44% | 10 / 0 / 230 | Fail |

17 advisor overrides produce five fewer safe stops, 1,360 fewer wait seconds, 50 fewer checkpoint/stop-handling seconds and 50 fewer recovery seconds. Work cost is identical to fixed 15%: 15,329 short-window percentage points and 122,923 long-window requests accumulated over cycles and tasks. Modeled handoff/recovery overhead decreases from 994 to 974 percentage points and from 7,534 to 7,384 requests. These are separate unit sums, not token counts, billing or normalized savings. Unknown stops: 80 to 79. The original adaptive has 13 forced stops but the longest elapsed sum. The context policy is still 23.61% slower than the zero-loss control; relative safety depends on the actual value of an interruption.

The new end-to-end screen (predeclared 5% paired time reduction without more forced stops/rework or fewer completions) fails on both suites; earlier first-stop acceptance also failed. No default change. All timings above are simulated; no extrapolation to five-hour/seven-day actual quotas.

## Local profile

100 warmed calls to the unchanged Context ETA advisor, two fresh windows, verify phase, cohort 274, fits 192: 48,088,074 process CPU nanoseconds total, 0.481 ms per call. This single measured pass excludes observation generation, archive building, provider transport, daemon idle overhead, persistence, and actual model execution. It is not a statistical percentile or resource/RSS benchmark. See [profile JSON](context-profile.json) and prior M2.5 observer profile.

New tests: full operation preservation; zero-loss vs bounded redo; repeated durable-cursor simulation (not actual SQLite or workspace); unknown telemetry and bounded retry; deadline/cycle limit; external load and recovery charges; invalid input and explicit advisor; deterministic independent wall schedule; paired output and time-accounting totals.

Local Git blob SHA-1:
- continuum/multicycle.py: 9cf65841bb5801eb806c160734fc773044bc759f
- tests/test_multicycle.py: 2d57594786925fc9545bf1df6d0b64fff6d996b7
- evidence/m2/multicycle.json: fb40a089cebeb7e9b999ae9ccf4bd840abb7adcd
- evidence/m2/context-profile.json: be58d7821bfdd6886a4ef8cfdf6c18c7b47768c5

Limitations: simplified full resets, fixed step times, assumed bounded replay loss and known handoff/recovery costs, current synthetic phase labels, fresh dedicated recheck assumption, no actual semantic quality/replay safety, durable scheduler or provider compatibility. The no-go is for adoption on these experiments, not proof that ETA is inherently ineffective. Keep M2 open; proposed next disposition is conservative fallback review plus authorized real telemetry measurement. See [contract](../../docs/design/multicycle-contract.md).
