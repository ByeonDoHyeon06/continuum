# M6.2 — Offline comparison execution

The accepted [M6.1 protocol](m6-benchmark-protocol.md) is unchanged. Only explicit synthetic manual delay was added to the M2.6c simulator: six full wall ticks before creating the recheck planner after each forced recovery, continuing wall demand and resets. Default behavior and previous results remain unchanged. No real waiting, host action or model call.

Run `python3 -m experiments.m6.compare` after the full test suite. The CI step emits the manifest before outcomes, all 288 matched rows (five arms, result fields as declared in summary), subgroup and overall reports. Reconstruct raw JSONL by stripping CI timestamp prefixes from M6_* lines. Separate regression suite is mandatory for the fault gate. No code path declares the combined gate from numeric output alone. No statistical or real-quality claim. Results to be recorded after CI; no M6.3 or optimization authorized.
