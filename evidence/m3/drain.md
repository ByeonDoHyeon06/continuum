# M3.1 — Synthetic cooperative drain verification

Date: 2026-12-05. Linux/Python 3.13.5. PR #17 confirmed merged at f103d9f4853d5c38ea33689b91399e64d9e89eed. No provider execution, model inference, live process control or scheduler.

Reproduce:

    python -m unittest discover -s tests -p test_drain.py -v
    python -m unittest discover -s tests -q

Observed: 172/172 prior tests (11.077 s); 11/11 new tests (0.105 s); final 183/183 (12.041 s). Local suite durations, not operational timing.

| Verification | Result |
| --- | --- |
| Empty inventory cannot checkpoint without explicit quiescent boundary; exact binding/request preserved, duplicate persistence rejected | Pass |
| Read, mutation and unknown effects require individual settlement receipts | Pass |
| Quiescence with a pending mutation blocks; no new checkpoint/wake | Pass |
| Uncertain outcome and forced interruption block | Pass |
| Incomplete inventory and untracked operation handled conservatively | Pass |
| Exclusive deadline checked again before persistence | Pass |
| Late event cannot backdate readiness; clock regression rejected | Pass |
| New operation invalidates a prior boundary | Pass |
| Owner/attempt/generation/revision fences, sequence, receipt and event time validation | Pass |
| Stale task and unsupported fake pause capability | Pass |
| Invalid inventory and authorization/deadline bounds | Pass |

Local tested Git blob SHA-1:
- continuum/drain.py: 9129e69ee7eb5a9a2d03ca13f60e1df48a5359e4
- tests/test_drain.py: e4d3fd9cacd309b392b167994601db92f65ba7d2

The positive fixture invokes the existing synthetic checkpoint/wake transaction only after an explicit safe boundary. The negative paths persist BLOCKED without producing a new wake. No durable drain receipts, real stop proof, actual artifacts, host event authentication, or crash recovery tested in this slice. The old synthetic checkpoint API remains available to earlier fixtures; the new helper is an explicitly selected path, not an enforcement boundary for all callers. M3.2+ and original live gates remain open.
