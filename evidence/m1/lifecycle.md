# M1.1–M1.2 offline verification

Date: 2026-12-05. Environment: Python 3.13.5, local Linux. Run from repository root:

    python -m unittest discover -s tests -v

Result: 11 test methods passed (including a 9-state × 13-action transition matrix, 117 subcases). These tests validate pure, in-memory candidate transitions; no provider calls, scheduler, or storage. Runtime dependency additions: zero.

The versioned dataclasses distinguish task, generation, revision, attempt, request and scope references, original completion criteria, host identity and authorization fingerprints. A normal turn completion is not a task completion; completion requires matching criteria and a receipt reference. Supersede cancels the old task; registering a new authorized generation is a separate operation. The reducer never grants host execution rights. A checkpoint/wake or completion receipt is currently a reference supplied by a trusted caller, not verified or persisted by this slice. Evidence authentication, atomic CAS, durable checkpoint and wake, per-session exclusivity and new-generation registration remain future work. Python 3.11/3.12 and other OSes not tested. No live provider support is claimed.

Historical evidence for the original single-binding slice; the current contracts and regression results are recorded in [M1.2a portability evidence](portability.md).
