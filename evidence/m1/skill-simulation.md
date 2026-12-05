# M1.4 — Offline skill and fake-provider evidence

Status: locally verified, simulation only. Date: 2026-12-05.

## Reproduction

Environment: Linux, Python 3.13.5, standard library and local SQLite. From repository root:

```sh
python -m unittest discover -s tests -v
python -m continuum.demo
```

Result: 45/45 unit and integration tests passed (35 M1.1–M1.3 regression tests + 10 new simulation tests). Latest local run: 1.030 seconds; this is test-suite runtime, not a performance benchmark.

| New test | Evidence |
| --- | --- |
| Explicit activation | Fake namespace enforced; no implicit opt-in or live adapter |
| Same-session cycles | Two resume cycles, including durable store reopen; original contract and binding unchanged |
| Unknown quota and unsupported capabilities | Waiting/manual without state mutation; due-time and exact-binding guards |
| Unsupported pause / unresolved operations | Manual fallback or BLOCKED; no pending wake after unresolved operations |
| Turn versus task completion | Incomplete/duplicate/unknown criteria cannot complete the task |
| Cancel and stale snapshots | Terminal cancellation retires wake; stale resume rejected |
| Transfer authorization | No implicit transfer; unsupported target and mismatched destination rejected |
| Cross-provider simulation | Source fenced; new binding and epoch; reopen, duplicate bind rejection and completion |
| Cancel pending transfer | Cancellation prevents destination binding |
| Live-binding rejection | Fake controller cannot act on a non-fake active binding |

## Demo output (observed)

- same-session: registered → running → draining → waiting → resuming → running → completed; task demo-task; session demo-session-a; epoch 1; pending_wake false.
- explicit-transfer: registered → running → draining → waiting → transferring → resuming → running → completed; task demo-task; session demo-session-b; epoch 2; pending_wake false.

Both traces are produced by the actual offline code against separate temporary databases; all identities and evidence are fabricated. They do not establish real provider support.

## Source identity (Git blob SHA-1)

| File | SHA-1 |
| --- | --- |
| continuum/simulation.py | 584bcdcb99788db2da437b46617d0031b180aa21 |
| continuum/demo.py | 666897fc267e6fd2595823c0b63f117af7d23ab3 |
| tests/test_simulation.py | 33b8398117619461d456d02743e3006e3794ff69 |
| SKILL.md | b1cdf3427a5635e54e1bdfa7bab94ce73bed9b9a |

Local and remote blob identities matched. No external CLI, credentials, scheduler, provider request or live artifact was used. Actual host pause, resume, authenticated authorization and process/workspace fencing remain unverified. M1.5 and subsequent milestones remain open. See [skill contract](../../docs/design/skill-contract.md).
