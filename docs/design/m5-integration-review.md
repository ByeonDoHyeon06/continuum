# M5 offline integration review and proposed next disposition

Date: 2026-12-05. PR #24 merged. All seven offline work packages have recorded evidence (345/345 on two CI runs at M5.6). This review adds package smoke tests and narrow corrections; their CI passed twice (348/348), PR #25 merged; see [evidence](../../evidence/m5/integration-review.md). This is not a real M5 exit or authorization to start M6.

| Slice | Evidence | Remaining live gap |
| --- | --- | --- |
| M5.1 | 298/298; common typed discovery | authenticated scoped evidence |
| M5.2 | 308/308; Codex fixtures | quota, safe pause, exact real resume, Goal ownership |
| M5.3 | 320/320; Claude fixtures | hook costs, native arbitration, exact real resume |
| M5.3a | 329/329; reviewed artifacts and mock ownership tested separately | real same-host transfer and exclusive writer proof |
| M5.4 | 338/338; Gemini fixtures | quota/reset, safe stop, actual settings and resume |
| M5.5 | PR #23 reviewed documentation | no hosted/API execution path |
| M5.6 | 345/345; packaging and advisory diagnostics | real installation, CLI versions, OS/auth combinations |

Review findings: M0 chose Python >=3.11; packaging mistakenly reported 3.10 as sufficient. Align the declared floor, still unverified on 3.11 itself. The bundle manifest parser accepted duplicate keys and bool-as-int schema; reject both. Verify trusted locally generated extracted bundles independently of the source checkout for all three targets, including setup status, bundle status and both synthetic demo paths. These tests do not exercise native skill discovery. The ZIP is an instruction/core preview, not a complete reproducibility archive (raw evidence and experiment scripts excluded); use the full repository for experimental reproduction. No package authenticity or safety against concurrent untrusted source mutation claimed.

## Gate decision

- Offline M5 preparation: evidence complete for original slices; integration review verified and merged via PR #25.
- Real M5 exit: NO-GO. No verified real provider operation, no installed-host capability upgrade, no v0.2.0/v0.3.0 tag.
- Original M2 live and policy-adoption gates, M3 safe pause and M4 exact same-session trial remain mandatory. Real M5.3a requires them plus verified Claude authority and quiescence.
- M6 was NOT authorized by this review alone; subsequent owner approval of the offline direction is recorded in [M6 disposition](m6-offline-disposition.md). Two next choices for owner review:

1. Prefer authorized installed-host E-M0-02 one-shot read-only Codex diagnostic, verify complete quota windows, scope, freshness and precision. Do not induce exhaustion; stop if evidence incomplete. Proceed to live safe-pause/resume only via separately approved bounded tests.
2. If host is unavailable, separately approve an offline-only M6.1/M6.2 disposition: freeze workload fixtures, endpoints and baseline/rubric; deterministic replay/fault tests only, label synthetic results. No real quality/overhead/benefit conclusion, policy adoption, M6.3 live trials or stable release. M6.4 optimization only against separately reviewed measured offline bottlenecks; M6.4a real transfer and M6.5 stable decision remain gated. A subsequent explicit disposition is required.

Retain prior negative predictor results; a larger synthetic suite is not evidence of superior live quality or value. Prefer native reactive/delegated or manual when actual capabilities are not verified. See [M5 plan](../milestones/m5-adapters.md), [M5 disposition](m5-offline-disposition.md), [M2 disposition](m2-offline-disposition.md), [M6 plan](../milestones/m6-evaluation.md).
