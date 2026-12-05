# Multi-cycle reserve evaluation (M2.6c)

Status: offline experiment completed; no policy adoption. No real provider, scheduler, user-history collection or host mutation.

## Protocol and assumptions

Use the unchanged M2.6b predictor/archive (seed 20261210) with two newly generated sets of 120 tasks (seeds 20261213 and 20261214; the second adds two verify steps). Seven policies use identical tasks, initial limits, reset periods and separately seeded wall-time external demand and missing/drop schedule. The wall schedule, not the task cursor, determines competing demand during work, pause and recovery. Task-specific active polling lag remains supplied by the synthetic task; dedicated rechecks are modeled as fresh unless a drop or partial coverage occurs. The archive's external-demand distribution differs from the wall-time generator, so this is not a matched real provider distribution.

Every operation, stop-handling action, fresh recheck and recovery consumes one synthetic tick (10 seconds). The task cursor advances only when the complete operation fits all true budgets. Resets are independent periodic full replenishments. Failed operations or checkpoint/recovery charges consume up to their requested native units in each window without implying semantic completion. The modeled checkpoint spends the specified handoff cost and preserves the cursor; no new checkpoint charge if no new progress. Recovery costs half the handoff rounded down, at least one unit when handoff is nonzero. A forced interruption loses up to two successful operations since the last checkpoint (zero for the idealized native-zero-loss control). All costs are scenario assumptions, not measured actual agent costs. Replayed operations have identical inputs and required steps; repeated external side effects are not modeled. Phase signals reflect the current logical cursor, including after rollback, not independently measured active wall time. Verification steps remain mandatory.

All policies use the actual M2.3 EligibilityPlanner for bounded rechecks with fresh measurements, deadline, retry/backoff and recovery cost included in the operation estimate. READY is simulated; a recovery charge occurs on the following tick and can fail. This is not atomic live launch authority. The reactive controls do not poll during work. The zero-loss control gives native resume the optimistic assumption of retaining all completed work, but uses the same synthetic recheck and recovery as other policies; it is not a measurement of an existing native product. Managed policies use the same observation guard; unknown telemetry stops work and attempts preservation, observed exhaustion counts as forced. Context ETA reconsiders only fixed-15% DRAIN; no new threshold tuning. This suite supplies no special bounded-finish estimates. The simulator stops at completion, blocked recheck, 24 interruption events or 400 ticks, whichever occurs first. The recheck engine is in-memory; no real scheduling or task-store integration.

## Metrics and screen

Record paired completion outcomes, total elapsed time (operation, stop/checkpoint, recheck/wait and recovery ticks), forced and safe-stop counts, uncertainty stops, rework, polls and native-window work and overhead consumption separately. Retain exact per-task results in reproducible --rows output; publish aggregate and paired summary. Quality is represented only by executing every specified synthetic operation through the verification phase; this cannot test real output quality or safety of checkpoint/replay.

Before running the comparison, set an engineering screen for the new end-to-end metric: compared with fixed 15%, no reduction in completion count and no increase in forced stops or rework, plus at least 5% reduction in elapsed time over jointly completed pairs. The earlier first-stop gate is not waived. This is not a statistical test. Report the stronger native-zero-loss and other fixed controls regardless of the screen.

## Disposition

Both new suites fail the elapsed-time screen. Across 240 paired completed tasks, context ETA saves 1,460 synthetic seconds (1.44%) versus fixed 15%, with unchanged 21 forced stops and 42 lost operations. The idealized zero-loss reactive control is faster but has more forced stops. No adaptive default replacement is justified. Do not conflate lower forced interruptions with lower end-to-end time or claim actual model quality preservation.

The offline M2.6 research packages are implemented; M2 policy adoption and the verified telemetry gate remain open. Recommend review of a simple conservative fixed/native fallback and actual telemetry feasibility before any further synthetic predictor tuning. That is a proposed scope decision, not an accepted fallback, permission to advance to M3, or release approval.

See [results](../../evidence/m2/multicycle.md), [aggregate data](../../evidence/m2/multicycle.json) and [profile](../../evidence/m2/context-profile.json).
