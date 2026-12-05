# Evaluation and release criteria

## Hypothesis

Proactive reserve and deliberate handoff improve reliability or reduce rework compared with native reactive recovery, without lowering quality or imposing meaningful token/latency overhead. If evidence contradicts this, redesign the reserve or use native delegation rather than adding complexity for its own sake.

## Matched experiment

A: unchanged agent, manual continuation on quota stop. B: best supported native/reactive auto-resume (or a documented equivalent). C: Continuum proactive reserve. Keep provider/version, model, reasoning, permissions, task snapshot, tests and workload constant; randomize run order. Use deterministic quota trace simulation for reproducible fault coverage, then authorized real-quota validation; label simulated vs real and do not extrapolate blindly. M2.4 [first-interruption comparison](replay-contract.md) is an offline baseline, not the complete M6 matched evaluation; it records negative results versus fixed thresholds and does not measure task quality or real restart success.

Workloads: short tasks with no quota interruption (measure overhead), long code changes with objective tests, code with dirty workspace or pending external actions, research/writing with rubric, shared/multiple quota windows, crash/restart/cancellation scenarios. Include cases where proactive interruption is worse, unnecessary or impossible.

## Separate transfer evaluation (M6)

Do not pool cross-provider transfer with same-model resume metrics. Match source/target provider versions, target model/reasoning, permissions, original criteria, workspace and workload between explicit manual handoff and Continuum transfer; compare target performance with a fresh target-only baseline where informative. Measure transfer fidelity, verified task completion, rework, checkpoint/import cost, time to completion, disclosure/authority violations and duplicate side effects. Report provider differences rather than claiming unchanged model performance. Include uncommitted changes, ambiguous operations, rejected approvals, stale source wakes, corrupted or missing artifacts and source/destination crash. Pre-register non-inferiority margin and practical benefit; no critical safety violation or skipped criteria. Report separate results per direction; no stable transfer claim without passing evidence.

## Metrics

| Metric | Definition / proposed target |
| --- | --- |
| Final quality | Blind rubric + objective test/security results; pre-register non-inferiority margin per workload (initial suggestion: 2 points / 100); no critical regression or skipped required checks |
| Scope/authority | Zero out-of-scope execution, unapproved actions, terminal wakes and duplicate side effects in gate tests |
| Normal monitoring | Zero additional model inference calls |
| Normal-path overhead | Report skill/context tokens, latency, CPU and memory separately; target p95 wall-clock overhead under 1% for sufficiently long no-interruption runs, also report absolute overhead for short tasks |
| Management token overhead | Target under 1% for representative long tasks; include skill loading, handoff, resume and repeated context; report actual tokens and provider quota separately, not as equivalent |
| Recovery success | Resumed correct task/configuration without human intervention among eligible cases; aspirational >=99%, report sample size and confidence intervals |
| Forced stops | Forced quota exhaustion without safe checkpoint / eligible runs; compare vs B |
| Rework | Duplicated actions, repeated analysis, changed/repeated files, lost work; compare vs B |
| Quota efficiency | Remaining allowance abandoned at pause, total provider usage, false pause/late pause rates, total useful completed work per comparable budget |
| Completion time | Active time, waiting time, p50/p95 elapsed time to verified completion (include extra quota windows) |

Initial targets are proposals, not achieved results. Define sample size, power and practical improvement margin before live experiments; small samples establish feasibility, not population-level claims. For example, even zero failures in a small trial does not substantiate 99% reliability.

## Gate

Require no critical scope/security violations, no unauthorized changed model/reasoning/verification policy (same-session must remain identical; transfer uses explicitly selected settings and separate evidence), and quality non-inferiority. Demonstrate a practically meaningful advantage over B on at least one prespecified primary continuity metric (safe handoff rate, recovery/rework or successful completion), without unacceptable quota waste or latency regression. If reactive native mode wins, support native mode and reassess proactive product value. Do not claim universal support or release stable proactive functionality on insufficient evidence.

Persist experiment manifests, versioned fixtures, raw sanitized traces, scripts, rubric and results in evidence/ when experiments exist. Document exact execution environment, costs, exclusions, failed trials and reproducibility limits. Keep docs/ for planning and conclusions, not raw results.
