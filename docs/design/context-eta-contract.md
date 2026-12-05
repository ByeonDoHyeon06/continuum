# Phase-conditioned joint completion prediction (M2.6b)

Status: experimental offline implementation, not an adopted policy. Builds on the owner-approved dual-time research in [ETA contract](eta-contract.md).

## Model and decision

Rather than extrapolating one high quota-consumption rate across the whole future, distinguish the risk during telemetry lag from the future work itself. Match a bounded in-memory history to an exact externally selected TimingProfile (quota scope, task type, configuration) and ordered native-unit inventory. The simulation supplies prepare/implement/verify phase-entry signals and elapsed phase time. These are current observable synthetic signals, not the total future phase length. Real phase classification, host event attribution and exact configuration verification remain unimplemented.

PhaseRecord stores an opaque task reference, phase, observed phase length, known phase exit, completion/censoring label, and chronological gross demand and contemporaneous operation estimates from phase entry to completion or censoring. This includes later phases when observed. Archive scenarios model phase-exit events at the boundary even if censoring occurs there; real capture must verify that event. Retain at most 2,048 records per profile by default; one record per retained task/phase, reject conflicting duplicates, evict oldest on overflow. The research archive is static, not a production recorder or updater. No actual user history or prompts are collected. A future opt-in collector must authenticate source, distinguish active from wall time, handle repeated phase entries and resume, update censoring records without double counting and support deletion/retention.

For current phase age (aligned to the simulated step duration), retain records that have not demonstrably exited that phase by that age, excluding the current task. Early-censored records remain ambiguous in the denominator; only completed trajectories count as successful fits. Require at least 30 cohort records, 30 with an observed next step and 10 observed completed records. Insufficient history abstains.

Per applicable window:
- Reject missing, stale, unsupported, incomplete or incompatible quota data, unknown reset and exhausted windows.
- For telemetry age > 0, require at least three compatible same-reset intervals and subtract age times the maximum observed gross rate including measurement error. For fresh telemetry, this age margin is zero.
- Available budget = remaining minus measurement error, telemetry-age margin, handoff and safe-boundary costs, floored at zero.
- Require the next-operation estimate plus empirical 90th percentile positive historical estimation error to fit strictly below this budget, independently per window. The recorded gross demand includes synthetic external consumption; it is not assumed to be exclusively task consumption.
- For each observed completed trajectory at this phase age, evaluate the remaining gross demand jointly across **all** windows and the remaining time strictly before the earliest known reset; no future reset credit. Count a fit only when every budget and time constraint fits. Do not multiply marginal probabilities or combine quota units.

Research threshold: at least 80% of the entire retained cohort must fit. This empirical fraction is not a calibrated individual probability, confidence bound or guaranteed risk limit. Cold start, unreliable phase/age or lag risk, incompatible units and insufficient history leave the existing DRAIN unchanged. The experimental advisor can only reconsider fixed-15% DRAIN in the offline first-stop replay; it cannot override UNKNOWN or WAIT, cannot change the base policy's ALLOW decisions, and cannot grant actual execution. No changes to model, reasoning, verification requirements, reserve.py or previous replay data.

## Evaluation protocol

Use a new synthetic archive (seed 20261210; 900 tasks) and two unseen sets of 240 each (seeds 20261211/20261212). The second set shifts verification-phase duration by two steps. The generator deliberately gives phase-specific demand distributions; the current phase is supplied by the simulator. The thresholds and gate are fixed before the initial replay; the old M2.5 practical gate remains unchanged. This is a first-stop comparison, not a real task completion or calibrated distribution-shift guarantee. No actual task quality, real quotas, dynamic profile learning, operating overhead or full continuation cycles are measured.

M2.6b result: 17 DRAIN overrides across 480 traces; both suites improve first-stop completion and useful work without increasing forced stops, but neither meets the minimum 5% work improvement or 10% forced-stop reduction in the existing gate. No default change. Retain [raw results](../../evidence/m2/context-eta.json) and [evidence](../../evidence/m2/context-eta.md). The disclosed sets are no longer unseen.

M2.6c [multi-cycle evaluation](multicycle-contract.md) completed offline with fresh tests, modeled checkpoint/recheck/recovery costs and advisor CPU profiling. Both paired elapsed-time screens fail. No default change; do not infer live safety or skip real telemetry/host integration gates.
