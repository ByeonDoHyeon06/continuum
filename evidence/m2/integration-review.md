# M2.7d — Offline integration review

Date: 2026-12-05. Linux, Python 3.13.5. PR #17 extends head c19251428ff64a957a65c1a03742f1b2af687219 without merging. No real provider account read, model inference or external scheduler.

Reproduce:

    python -m unittest discover -s tests -p test_integration_review.py -v
    python -m unittest discover -s tests -q
    python -m continuum.multicycle
    python -m continuum.codex_telemetry --read-quota

Observed: 5/5 dedicated integration tests passed (0.038 s); 172/172 full Python tests passed (11.271 s). These are local suite durations, not operational resource measurements. The multicycle aggregate matched the previous local report byte-for-byte. The actual diagnostic preflight again returned exit 3, {"status":"blocked","reason":"codex-not-installed"}.

| Check | Result |
| --- | --- |
| Explicit fixed baseline used for initial recheck hint and fresh result | Pass |
| Invalid/conflicting policy selection rejected | Pass |
| Redacted Codex diagnostic cannot be ingested as a snapshot; asserted live status rejected by offline decision path | Pass |
| Manually composed fake lifecycle, baseline DRAIN, positive shadow diagnostic, learning journal, checkpoint/recheck/resume and original criteria completion | Pass |
| Fixed recheck independent of shadow advisor | Pass |

The integration fixture uses a 17 percentage-point observation: fixed 15% plus next-operation cost drains, whereas the original cold-start adaptive policy allows. The fixed recheck path waits for a fresh eligible sample; a sample at the reset with unchanged 17 points does not authorize READY. A separate composed fixture preserves the exact original request and execution binding, rejects incomplete completion criteria, and clears pending wake on completion. Its interrupted forecast remains censored even after eventual completion. These are manually composed synthetic calls; there is no automatic controller policy/learning integration, durable recheck state, real safe boundary, host checkpoint or verified output quality.

Local Git blob SHA-1:
- continuum/eligibility.py: 6089f34f7912ecf161833a58bf8d9f803c4011d0
- tests/test_integration_review.py: 208049a8e01276b9b509722a3e8b93d8adef5680

Disposition: GO for the next reviewed offline M3 work package after PR #17 merge; NO-GO for live operation and predictor adoption. The live M2 exit and E-M0-02 remain blocked; no release tag. See [offline disposition](../../docs/design/m2-offline-disposition.md).
