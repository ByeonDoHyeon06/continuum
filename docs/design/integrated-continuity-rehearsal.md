# Experimental Integrated Continuity

## One initial approval for foreground work and read-only observation

The existing `run-native` preview binds the original request and completion checks to a Git commit, managed checkout, edit paths, read-only context, model, reasoning setting, and permission profile. The foreground deadline bounds the native work and its independent tests. A separate task deadline bounds delayed observation and any proposed Canary.

Use an updated checkout or the installed `continuum` command in a virtual environment. `python3 -m continuum setup-status --provider codex --check-local` checks local Python, the pinned Codex CLI and the user systemd manager without authenticating or querying the provider. `python3 -m continuum run-native --help` and `python3 -m continuum canary-approval --help` show the available flags. The setup report leaves authentication unknown. The explicitly approved task checks its existing ChatGPT binding at runtime.

Use `--observe-on-limit` for the standard bounded two-read opt-in. The individual flags for the authenticated observation path are `--experimental-continuity` and `--activate-continuity-observation`. Without the activation flag, the continuity options remain a file-only rehearsal and authenticated execution is rejected. Live observation uses the existing file allowlist, network-disabled edit profile, ChatGPT auth, and read-only named unittest verifier. Directory scope and model shell remain outside this mode.

```sh
python3 -m continuum run-native --preview 'Improve the operator status diagnostic.' \
  --change continuum/operator.py \
  --require-text continuum/operator.py='approved diagnostic text' \
  --test test_operator.py --max-turns 2 --seconds 120 \
  --experimental-continuity --activate-continuity-observation --task-ttl-seconds 28800 \
  --allow-initial-quota-read --allow-quota-read
```

This is an example preview. Use the actual task request, paths and independent test. Re-run without `--preview` and confirm the exact preview once. In a noninteractive shell, pass its digest using `--approve`. `continuum status --task <task>` reports the two deadlines, remaining allowances, nearest observation, last durable result, and manual recovery. `continuum cancel --task <task> --confirm` revokes the exact SQLite task and stops its projected timer when available. `continuum status --task <task> --recovery` verifies and identifies the stored workspace and exact Thread for manual inspection.

## Reuse project defaults

For regular development, run from the chosen source repository, select a committed base and pass the request, an exact file list, committed read-only context and an immutable named unittest verifier. The preview seals the committed `tests/` tree, the fixed unittest command and repeatable `--verification-support FILE` dependencies outside that tree. Keep the verifier and its dependencies separate from model-written development tests. Use the new preview for the task. Set foreground time, total Turns and overall lifetime separately. Review the resolved permission profile and choose quota opt-ins for this task. The authenticated preview exposes `foreground_turn_limit` alongside the total Turn cap and any reserved Canary slot. Normal completion ends the run. A verified natural limit leaves a checkpoint to inspect through private recovery status and can schedule the already approved one-shot read. Edits remain in the managed checkout for review and integration.

The command is long because it combines reusable project information with task-specific scope and authorization. Today a local shell array can hold a project's recurring flags for `--context`, `--test`, `--min-tests`, `--seconds` and `--max-turns`. Choose the repository with the current directory. Supply `--change`, `--require-text` and observation opt-ins for the actual task. Pass those same arguments to the existing preview and explicit approval steps.

```bash
cd "$project_checkout"
defaults=(--context continuum/lifecycle.py
          --test test_experimental_runtime.py --min-tests 14 --seconds 180 --max-turns 2)
task=(--change "$edit_path" --require-text "$edit_path=$completion_text")
observation=(--experimental-continuity --activate-continuity-observation
             --task-ttl-seconds 612000 --allow-initial-quota-read --allow-quota-read)

python3 -m continuum run-native "$request" "${defaults[@]}" "${task[@]}" "${observation[@]}" --preview
# To run the reviewed task, repeat the command without --preview and type run.
```

Choose project flags and an independent test that cover the actual change. The example lifetime covers both the five-hour and seven-day quota windows. Include `--allow-canary` only when intentionally reserving a Turn for later candidacy. In the example that leaves one foreground Turn. For a task that does not need quota observation, omit the entire observation array.

An explicitly selected profile can supply the same settings. Place it at the project root, or set a relative workspace below the profile directory. Use committed source paths and a committed verifier.

```toml
[native]
workspace = "."
changes = ["continuum/operator.py"]
context = ["continuum/lifecycle.py"]
test = "test_operator.py"
min_tests = 10
seconds = 180
max_turns = 2
task_ttl_seconds = 612000
```

```sh
continuum run-native --profile continuum.toml --preview 'Improve the operator status diagnostic.' \
  --require-text 'continuum/operator.py=approved diagnostic text'
```

The approved file scope comes from the task's write arguments or required-text paths within the profile ceiling. The test and minimum count are verification requirements. You can reduce execution budgets and declare more read-only verifier support. The TOML holds no activation flags, credentials, model routing, or read or Canary consent. Those decisions remain explicit CLI inputs. The preview includes the resolved settings and profile digest.

## From a terminal limit to scheduled observation

1. App Server must report an exact final `usageLimitExceeded` on the owned Thread and Turn. Verify the durable terminal, idle state, settled file receipts and Git manifest. Store the existing recovery checkpoint and shut down the foreground App Server before starting any quota read.
2. Bind independent account routing to the original ChatGPT credential source and sealed settings. Use a recent matching account Advisory with a future full-window reset hint when available. Otherwise, consume the separately approved initial-read allowance in SQLite before using it. The latest full-window hint chooses when to look again. It represents a time to sample the account. The task's limiting meter and model-specific coverage remain unknown. An unproved account, observation failure, or unusable hint leaves the checkpoint ready for manual recovery.
3. With scheduled-read consent, book one SQLite Wake 60 seconds after the hint. Its read authority ends at the earlier of the task deadline or six minutes after the hint. The foreground process installs a transient user timer and exits. The timer starts a new process in a fixed environment. The process verifies the exact Wake and read Lease, clock witness, checkpoint, original account, pinned executable and credential source, and saved sample. It retires the Wake before the quota RPC. Expiry, cancellation, scope changes, duplicated calls and uncertain responses cannot create a new read allowance. Each read uses a short-lived read-only App Server with a 30-second service ceiling. The same-boot clock witness fences stale callbacks after reboot or clock drift. Reprojection after a reboot needs separate review.
4. Persist the account Advisory in Shadow and its digest in the task journal. Provider measurement time, model applicability and exact remaining tokens stay unknown. A confirmed account sample leaves execution eligibility unset.

The file-only rehearsal exercises the same lifecycle with fixture replies. The production-shaped callback and its failure paths are also tested with a local protocol fixture. The first live synthetic timer fired but stopped before the RPC because the service could not resolve Codex. The corrected one-shot retry verified a pinned absolute executable, a matching account and an actual Advisory, durable SQLite reload, duplicate blocking and cleanup. A natural limited task has yet to exercise this path. [Offline rehearsal](../../evidence/live/native-workspace/integrated-rehearsal.md), [first live timer](../../evidence/live/scheduled-quota/advisory-first.md), [authorized retry](../../evidence/live/scheduled-quota/advisory-retry.md).

When a natural limit occurs, save the task ID and inspect `status --task TASK` for `state`, `checkpoint_present`, `revision`, `next_recheck_at`, remaining allowances and `last_continuity_outcome`. Use the same `--db` as the run if you supplied one. Use `status --task TASK --recovery` after the Controller exits to inspect the verified checkpoint, exact private Thread and terminal Turn. A missing next recheck means there is no scheduled read to approve. `advisory-timer-registration-failed` in the last outcome identifies a registration failure after the hint. The Wake is retired and the checkpoint remains available for manual recovery. With a scheduled read, the approval preview can select the current booking or accept an exact revision. Review and confirm that candidate before the read is due. The reset hint schedules an observation. A completed Advisory is still an account-level observation, and model availability stays unverified. If the task completes normally, finish without another model or quota call.

## Approved policy for a separate one-shot Canary

The strict automatic-resume gate continues to require verified execution eligibility. Experimental Canary admission requires the exact natural-limit checkpoint, idle Thread, original request, workspace and settings, matching account and credential source, separate initial one-shot consent, an unexpired task and available Turn budget. It also requires a newly verified account Advisory after the hint. The current implementation requires that local receipt to be at most 60 seconds old and still inside the read authorization window.

An explicit provider denial blocks the candidate. An unresolved previous denial also blocks when permission is unknown. A read failure, lost reply or account mismatch ends the candidate. A fresh verified account Advisory with unknown permission and no unresolved denial can only support nomination under this Experimental policy. Missing model coverage, server measurement time and exact remaining tokens are kept unknown. A provider-accepted Turn supplies evidence for that specific Turn only.

The initial `--allow-canary` flag retains one slot from the task's total Turn limit when real observation is selected. It records limited task consent. It neither makes the policy active nor allows a read Lease to send a model request. The internal execution path still requires separate activation and an exact approved task revision. It reopens the original Thread without overrides, verifies stored history and effective settings, and consumes the single execution reservation atomically before sending `turn/start`. It checks the acknowledged Turn, durable terminal and idle state, settled receipts, original scoped workspace, named verifier, and clean App Server exit. The provider's acceptance alone leaves completion unverified. Missing, refused or uncertain outcomes consume the reservation and block a later send. The resumed worker uses at most the original foreground duration, clipped to remaining overall task validity. The read callback can hand off the exact booking to a separately launched execution worker only if both activation gates are enabled. Both remain disabled.

A signed-out, network-isolated native-profile run on Codex 0.172.0 reopened the exact persistent Thread with unchanged effective config and binding fields. It used injected history, zero model Turns and zero quota RPCs. The authenticated natural-limit checkpoint and actual completion remain live validation items. [Redacted native-profile preflight](../../evidence/live/native-workspace/canary-native-preflight.json), [Codex App Server protocol](https://developers.openai.com/codex/app-server/), [systemd timer semantics](https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html).

### Keep approval separate from the 60-second evidence window

The read callback timestamps the receipt and closes the read authority. Current Canary admission requires an unchanged fresh Shadow sample received no more than 60 seconds earlier, inside the original read authorization and task lifetime. The execution worker also needs time to open App Server, verify identity and configuration, recover the same Thread, and reserve the one attempt. Waiting for a human to review the new Advisory first can consume the entire window. A sample that ages out leaves the checkpoint in manual recovery. It does not grant a new observation.

For the first real Canary, request separate candidate-specific approval once a verified natural-limit checkpoint exists and before the authorized scheduled read. Bind the approval to the checkpoint, booked revision, account, Thread, failed Turn, original request and settings, remaining Turn slot, execution budget, separate expiry and canonical Wake. Hold that approval in the existing SQLite grants table so the exact read Wake and its task revision stay intact. The callback publishes the observation to the journal. A separate execution worker can recover the persisted grant across exactly that Wake's retirement and successful Advisory receipt, check observation freshness at reservation and directly before sending, and submit at most one Turn. If any check, timing requirement or receipt fails, leave manual recovery without another automatic read or attempt. The first live task completed normally, so there is no candidate to approve.

For a future verified checkpoint whose read is booked, the local consent interface can resolve the current generation and revision:

```sh
continuum canary-approval --task TASK --seconds 30 --valid-after-read 90 --preview
```

Use `--generation`, `--revision`, and `--expires-at` when supplying exact selectors and an absolute expiry. The relative duration is anchored to the persisted due time. Review the private preview and substitute `--approve PREVIEW_DIGEST` for `--preview` with the same arguments. Use `--db` if the task uses a private nondefault database. The confirmation must be recorded before the booked read becomes due. The approval expires independently of the 60-second sample window and cannot outlive the original task. The resumed execution and its verification must fit the approved execution budget and absolute deadline. The command records a local grant. Actual Canary dispatch remains disabled and the read service only records an observation.

The offline Native Runtime fixture reopens SQLite after the local approval, processes the exact booked read, and admits one fake Turn from the existing grant. It also checks duplicate approval and dispatch, changed approval data, a fresh Advisory after grant expiry, an unexpired grant with an Advisory older than 60 seconds, explicit and unresolved denials, and read response loss. Reproduce with `python3 -m unittest discover -s tests -p test_native_workspace.py`.

### Separate execution Worker

The durable handoff is the exact task/generation and booked revision, carried through the existing SQLite grant, read retirement and successful Advisory journal entry. The internal Worker accepts that original identity and opens the same private database under the existing Controller ownership lock. It requires exactly the two expected transitions after the booked revision and independently verifies the one-shot grant, correlated receipt and fresh sample. Cancellation, an intervening revision or a live read Lease prevents dispatch. The read service retains no execution lease. After it commits the observation and closes SQLite, the gated handoff can enqueue the exact booking in a separate service. It requires corroborated rollover of the prior full windows and no remaining full reported window. The Worker independently validates the consent and 60-second sample before consuming a single execution reservation. Both handoff and live dispatch are disabled; the shipped Worker stops before opening SQLite.

The separate-process fixture used the real Worker entry point and replaced its provider with a local protocol double. It verifies that freshness expiring between reservation and send spends the reservation without sending a Turn. It also verifies that a failed independent check leaves the task blocked. [Offline handoff evidence](../../evidence/live/native-workspace/canary-worker-offline.md)

Integrated validation must cover the two gates separately. The supported approval path binds exact candidate consent to the booked revision before the read. The 60-second bound applies to admission. Inconclusive handoff closes the candidate and preserves the checkpoint for manual recovery.

## Phase 1 live Canary procedure

Use Experimental Continuity for necessary development work under its ordinary preview and approval. The [first live run](../../evidence/live/native-workspace/first-integrated.md) confirmed ordinary completion on one foreground Turn with the second slot reserved. It produced no natural limit. End normally completed tasks there. A first trial needs a task that naturally stops at a provider usage limit.

1. **Record the candidate.** Verify the durable terminal limit on the exact Thread and Turn, settled file operations, and the checkpoint manifest. Preserve the private SQLite and Shadow state. Report the task, generation, booked revision, verified checkpoint, owned Thread and terminal Turn, remaining Turn slot, original workspace and settings, independent test, proposed execution time and expiry, and scheduled read status. Keep these details in the private approval preview and redact identifiers and quota values from published evidence.
2. **Obtain separate consent before the scheduled read.** Use the exact candidate and its execution and verification budget with `canary-approval`. The approval must cover a single remaining Turn and the actual authorization window. Initial task consent and the read Lease supply no authority to dispatch.
3. **Check reset evidence.** Confirm that the booked Wake was retired by the authorized read and that the matching post-hint receipt is persisted. Compare the applicable observed windows within the existing read budget. Record any supported reset or rollover and leave unobserved or ambiguous quota semantics unknown. An elapsed hint alone does not establish a reset, and an account Advisory does not establish model availability. If the trial cannot confirm its reset requirement, record integrated validation as incomplete and stop the live attempt.
4. **Authorize the controlled activation and dispatch once.** The shipped Worker has `LIVE_CANARY_ENABLED = False` and `AUTOMATIC_HANDOFF_ENABLED = False`. Only after separate approval for the actual candidate and its live trial may a reviewed, isolated trial checkout enable the Worker for that trial. The original recovery checkpoint, installed Codex build, credential source, configuration and test must still match. During the valid Advisory window, use this internal Worker entry point with the approved booking identity.

   ```sh
   python3 -m continuum.runtime.native_canary --db PRIVATE_DB --task TASK \
     --generation GENERATION --booked-revision BOOKED_REVISION
   ```

   Keep the normal checkout and automatic launch disabled. End the isolated activation after the single trial, including when dispatch is blocked.

5. **Verify completion.** Match the acknowledged and terminal Turn to the original Thread. Verify idle state, settled receipts, the scoped Git manifest and the original independent test. Persist the outcome and verify Controller, App Server, and reservation cleanup before claiming success.

### Stop conditions

- Stop before dispatch on missing or expired consent, an exhausted Turn or time budget, a stale or changed Advisory, clock ambiguity, a mismatched revision, account, Thread, settings or workspace, a live read Lease, an unsettled operation, or a clear or unresolved provider denial.
- If the request was sent or its outcome is uncertain, preserve the reservation and evidence for manual review. Treat provider rejection, an absent terminal receipt, a failed independent test, or incomplete cleanup as a blocked trial. Leave the attempt consumed and avoid additional quota reads or approval extensions for that attempt.

The one-shot Worker and the split between read and execution authority are verified offline. Actual Canary and automatic launch remain disabled. A successful one-shot trial will supply evidence for this task only. Unattended activation has a separate approval and live gate.

The [first directory development trial](../../evidence/live/native-workspace/directory-development.md) completed with one native Turn and immutable verification. Its [unsigned preflight](../../evidence/live/native-workspace/directory-preflight.md) checked the directory boundaries and one pinned native executable. Model-controlled restricted shell commands remain unverified. M6.2 remains NO-GO.
