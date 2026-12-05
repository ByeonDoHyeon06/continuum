# M3.3 — Bounded handoff verification

Date: 2026-12-05. Linux/Python 3.13.5. PR #18 open at 37f1b332f2285f22181fc7cfdf0d24022de344cb; extends it without merging. No live provider, account, prompt submission, model inference or scheduler.

Reproduce:

    python -m unittest discover -s tests -p test_handoff.py -v
    python -m unittest discover -s tests -q

Observed: existing 194/194 passed (12.111 s); new 9/9 passed (0.086 s); final 203/203 passed (12.464 s). Suite duration is not a host benchmark.

| Verification | Result |
| --- | --- |
| Native exact session/binding and fixed signal, no original text duplication | Pass |
| Transfer original text and ordered criteria, strict wire round-trip, no raw private routing references | Pass |
| Explicit need for notes and exact reviewed digest; modified packet rejected | Pass |
| Original request and scope cannot be reinterpreted, normalized, or truncated | Pass |
| Fresh intent and destination/source fencing, permission and disclosure checks | Pass |
| Terminal, expired or incompatible owner/attempt/checkpoint rejected | Pass |
| Notes bounded by kind, length and allowed disclosure | Pass |
| Durable checkpoint restored from SQLite in a disposable Git fixture; preview does not mutate task, journal or wake | Pass |
| Serialized packet size includes wire escaping | Pass |

## Local microbenchmark

Using tests/test_handoff.py HandoffTests.setUp synthetic fixture, create native_continuation, preview() and preview(notes=(SemanticNote('progress','Parser was changed.'),SemanticNote('next-action','Run the original review.')),semantic_needed=True). Warm each by one call, time 1,000 repeated construction calls with process_time_ns, and measure len(encode(packet).encode('ascii')) once outside the timed loop. Single local pass.

| Candidate | Canonical bytes | CPU ms/call |
| --- | ---: | ---: |
| Native routing metadata and signal | 426 | 0.1901 |
| Transfer preview | 546 | 0.1802 |
| Transfer preview + two notes | 651 | 0.1937 |

No model calls in the code paths. These are fixture-specific byte counts, not token counts, network payload savings, provider inference latency or proof of quality. CPU timing excludes durable store retrieval and Git inspection; no statistical interval, real host cost or large-workload claim. Limits: caller-supplied original text/notes, synthetic receipts, local preview only, no authenticated approval, semantic truth verification, actual session continuity or mandatory artifact revalidation. Existing execution APIs unchanged. Original live M2/E-M0-02 and release gates remain open.

Local tested Git blob SHA-1:
- continuum/handoff.py: 613b67e8eead1492b99622bed7885ab4bd262d29
- tests/test_handoff.py: 747cf26a542378f0420bf9e0ff3b68cd5f0dc013

See [contract](../../docs/design/handoff-contract.md).
