# M0 disposition and provisional runtime selection

Date: 2026-12-05. This is an explicit redesign of execution order, not a waiver of real-provider validation.

## Evidence E-M0-03 — runtime and transaction probe

Run `python experiments/m0/stack_probe.py` without -O. Raw output: [local stack probe](../../evidence/m0/stack-probe-linux.json). Linux x86_64, Python 3.13.5, Node 22.16.0, SQLite 3.46.1. No agent CLI or rustc installed. GitHub DNS unavailable locally; repository operations use the GitHub integration. No provider credentials or account calls.

| Test | Median | p95 | Samples |
| --- | ---: | ---: | ---: |
| Python subprocess importing json and sqlite3 | 629.195 ms | 719.713 ms | 25 |
| Node subprocess printing JSON | 31.733 ms | 31.918 ms | 25 |

These are sandbox-specific subprocess timings, not equivalent production workloads or cross-platform performance claims. Additional exploratory 10-run medians: Python JSON-only 670.162 ms; Node JSON + node:sqlite import 23.286 ms. Node 22 emitted an experimental SQLite API warning. Rust not measured. Do not extrapolate or ignore the Python startup penalty.

SQLite: nine assertions passed across two connections: uncommitted writes invisible, rollback preserves both task and wake, commit makes both visible, stale revision update rejected, reopen preserves task and wake. This is not a power-loss, lease, multiprocess stress or scheduling proof.

## Decisions

- Provisional core: Python >=3.11, standard library SQLite, typed contracts and deterministic tests. This prioritizes a mature transactional persistence API and no third-party runtime dependency. Retain Node experiments as evidence rather than port them prematurely. Python cold-start cost is a real concern: use a resident controller for high-frequency events, avoid one Python process per poll/hook, measure startup/idle memory/CPU and IPC before distribution. Reconsider Node/TypeScript or Rust if measured product overhead fails. Python 3.11 compatibility and other OSes not verified.
- SQLite local state (WAL, transactional task/event/wake intent, explicit revision CAS); no shared network filesystem assumption. Scheduler behind an interface, fake implementation first; native OS scheduling and host wake requirements remain deferred to M4.
- First reference adapter candidate: controller-owned Codex App Server process, not attachment to arbitrary existing desktop sessions. Native Goals optional. Claude and Gemini adapters remain independent, and their live integration is not claimed.
- Separate deterministic Core development from blocked provider validation. M1/M2 may proceed offline; M3/M4 may build and test only simulated behavior while live gates remain blocked. No actual host activation, inference, recurring jobs or compatibility claims. E-M0-02 remains mandatory before any live proactive mode, and at least one verified real end-to-end path is mandatory to close M4 or issue v0.2.0. Existing M5/M6/M7 gates remain unchanged. If evidence disproves safe pause or quota coverage, redesign the adapter or downgrade its capability, not the quality/scope requirements.

## Go/no-go

GO for offline Core and trace-based testing; NO-GO for real provider operation until supported live probes succeed with explicit bounded authorization. This split removes an environmental dependency from deterministic development without declaring the original feasibility hypothesis proven. M0 planning gates are satisfied via documented redesign; live feasibility gate is deferred, not passed. M1 begins only after this change is accepted. Revisit selection on performance evidence. No tag or release implied.
