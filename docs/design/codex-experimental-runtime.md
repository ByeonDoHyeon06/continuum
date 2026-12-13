# Codex Experimental Runtime

The first mode owns a single foreground Codex Thread in a dedicated profile. It accepts one explicitly confirmed request, a selected model and reasoning effort, a clean dedicated owner-controlled Git checkout, one new top-level Markdown or Python file, and literal completion criteria. Python syntax is checked with the parser. Arbitrary test commands, shell/network tools, connectors, native Goals, workspace writes by Codex, app approvals, existing Threads and changes to existing files are excluded. Use only material the operator has authorized to send to Codex.

The App Server uses the reviewed Ubuntu 24.04 / Codex 0.172.0 ChatGPT-only profile with no native execution environment and no model fallback. The only dynamic tool stages bytes in a private draft. Continuum publishes a new file exclusively after the exact Turn has ended, the owned App Server has shut down, and the required content and original Git baseline have been checked. No draft or wrong completion can publish a file. The existing SQLite journal stores the original request and objective criteria privately, along with their binding digest, the workspace baseline and exact native Thread. Existing M1 CAS state transitions fence one Turn. Existing M3 drain, manifest and capture evidence persist verified quota stops without a Wake or timer. The M4 scheduler and quota admission never authorize an Experimental Runtime task.

For a reactive stop require an exact terminal persisted Turn, a matched structured `usageLimitExceeded` notification with the final native retry state, a paired tool inventory, no unknown effects and an idle Thread. Park it with a verified checkpoint and any staged draft. A timeout, disconnect, unexpected operation, unverified setting or workspace change leaves the task blocked. A cancellation stops admission, requests one exact-Turn interrupt when safe, and reports completion of cancellation only after verified stop and child exit. If the outcome cannot be proved, preserve the local records and report it as blocked. A foreground Controller is required while a Turn is active. Recovery exports only private, verified references for manual inspection; automatic continuation stays disabled.

A native exact-Thread read and Turn execution remain Codex responsibilities. Continuum keeps the operator's execution bounds, independent completion check, exclusive artifact publication and durable handoff. No new scheduler, database, forecast or credential strategy is introduced.

## First authorized trial proposal

Use a disposable clean checkout for one real project artifact, a new `RECOVERY-QUICKSTART.md` explaining how to inspect task status, detect pending effects, and decide when to continue a native session. Require a `# Manual recovery` heading and the sections `## Inspect status`, `## Check pending effects` and `## Continue in Codex`. Independently review that the instructions match the actual registration and recovery commands. Save the exact approved prompt before starting the Turn.

Proposed request for operator review.

> Draft a concise RECOVERY-QUICKSTART.md for Continuum. Use the main heading Manual recovery and the sections Inspect status, Check pending effects, and Continue in Codex. Explain how to read Continuum status, why unidentified effects need manual reconciliation, and when an idle exact native Thread can be considered for manual continuation. Do not describe automatic resume or claim a limit cleared. Submit the complete Markdown draft once.

Request separate authorization for one 120-second foreground run, one persistent Thread, one explicit Turn request, at most one cooperative interrupt, zero automatic retries and zero quota RPCs. Select the approved existing ChatGPT account, model and effort before launching. Permit only the confined draft tool and exclusive publication of the one new file. Stop on expiry, user cancellation, settings or workspace drift, unexpected requests, or uncertain receipts. A normal completion with an acceptable artifact is a valid outcome without a natural limit. A verified natural limit instead produces a parked checkpoint. An unknown outcome blocks further execution. Never generate load to create a limit.

Experimental completion means the pinned, narrow path can start once, independently verify local output or park a verified natural denial, cancel safely and export manual recovery evidence. Report normal completion, natural-limit handling and cancellation as separate evidence and validate each before broadening the scope. The production MVP separately requires supported packaging and uninstall, validated observation and policy gates, and separately approved live Canary and automatic continuation. Preserve the original M6.2 NO-GO.

## First live result

The single foreground completion case passed on Ubuntu 24.04.4 and Codex 0.172.0. The Runtime used one persistent Thread and one Turn with a verified local publication, then exited. Natural usage-limit parking and active-turn cancellation were not exercised in that run. The operator-friction review and native-tool delegation proposal are recorded with the [live evidence](../../evidence/live/experimental-runtime/first-live.md).

## Operator commands

Run from a reviewed source checkout. The standard bundle and `register` are still registration-only. The `run` example starts actual inference when confirmed. Use it only after separate approval of the proposed trial.

```sh
install -d -m 700 "$HOME/.local/state/continuum"
trial_db="$HOME/.local/state/continuum/tasks.db"
python3 -m continuum run --experimental --confirm --db "$trial_db" \
  --task recovery-note --workspace /absolute/path/to/clean-dedicated-checkout \
  --request-file "$HOME/.local/state/continuum/approved-request.txt" \
  --target RECOVERY-QUICKSTART.md --require-text '# Manual recovery' \
  --require-text '## Inspect status' --require-text '## Check pending effects' \
  --require-text '## Continue in Codex' --model APPROVED_MODEL --effort APPROVED_EFFORT --seconds 120
```

The inference budget includes owned App Server startup and shutdown. Local Git admission and final artifact verification add time. Use `--effort default` to leave effort unset only when the approved profile expects an unset Thread response. Monitor in another terminal.

```sh
python3 -m continuum status --db "$trial_db"
python3 -m continuum cancel --db "$trial_db" --task recovery-note --generation 1 --revision REV --confirm
python3 -m continuum status --db "$trial_db" --task recovery-note --generation 1 --recovery
```

Use the current revision from status for cancellation. A draining state means the Controller is still verifying the stop. A blocked state remains unresolved. If the owner disappeared, prefer native history inspection and reconcile local effects before acting on the draft or continuing manually. Explicit `--recovery` emits private request text, the exact Thread and terminal Turn when known, the dedicated profile location and a verified draft path when available. Keep this output private. Use the dedicated profile when inspecting the exact Codex Thread. Continuum does not submit a resume or expose its scoped draft tool to a regular interactive session. Prefer using the validated draft as an input to manual editing. The operator may separately continue natively after verifying the idle Thread, original settings and all effects.

The local auth-file provenance confirms that the same file was used throughout a run. It does not establish the provider account identifier, meter applicability or availability. Keep those fields unknown. Upon a verified natural denial, follow the existing [approved natural observation bands](codex-parked-wake-validation.md#natural-reset-observation-protocol) only after separately matching the account and observation scope. No automatic reset reservation is created. The [Canary policy](codex-reactive-mvp.md#canary-authorization-and-outcomes) still requires separate review and live authority.

The separate [native workspace experiment](codex-native-workspace.md) adapts the existing Runtime for multi-file Codex edits and one read-only native test. Its verification and active cancellation remain offline or pending separate live approval.
