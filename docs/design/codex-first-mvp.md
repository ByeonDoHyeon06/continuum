# Codex-first MVP delivery

The Codex-first MVP owns the request, worktree, execution bounds, checkpoint, observation and completion evidence. Codex owns inference, edits and exact Thread history. Keep the existing Ubuntu 24.04 and pinned Codex boundary while building the release candidate.

## Development

| Work | Implementation exit |
| --- | --- |
| Runtime and internal boundaries | The installed command, read callback and recovery worker run from the product package. Shared Codex transport is reusable by experiments. Local state and authority contracts stay compatible. |
| CLI and project settings | An explicit data-only project profile supplies reusable defaults. A resolved preview binds scope and the verification contract. Opt-in reads and execution consent remain explicit for each task. |
| Completion and natural-limit recovery | An independent verifier remains immutable across foreground and resumed work. A natural terminal limit produces a durable checkpoint and bounded observation. After a successful read a separate process can receive the exact approved booking, revalidate and atomically consume a single execution reservation before sending. Inconclusive results remain stopped and inspectable. |
| Distribution | Build an installable Python wheel with a command entry point. Verify the wheel outside a source checkout. Release publishing and licensing have separate owner decisions. |

Advisory observations provide no execution authority. The unattended handoff and authenticated Worker retain separate closed activation gates during development. A booking must have exact candidate consent under the current policy. A handoff failure preserves the existing checkpoint and shows a manual recovery reason. No retries, relaxed quota interpretation, provider changes or new scheduling backend are implied.

Update a meaningful group of changes together. Run tests and integrity checks directly affected by that group during development. Preserve the prior acceptance runs and M6.2 decision.

### Candidate closeout

Keep SQLite transitions, Wake projection, lease matching and Shadow snapshots behind bounded interfaces used by the packaged Runtime. Retain the on-disk schema. Let the operator inspect the resolved profile without starting a task, derive a Canary approval preview from the exact current booking, and see redacted explanations of rejected inputs. A relative Canary approval duration is anchored to the persisted read due time and is still bound by the exact confirmation digest.

Build the wheel with the existing Python packaging metadata. Run the installed command from a separate Git project and reopen task state created by the previous source checkout. Keep ordinary source builds and historical skill bundles separate from the install and upgrade smoke check.

## Integrated validation

On a frozen candidate, run the full offline suite and the install/upgrade check together. For a local checkout with setuptools and wheel available:

```sh
python3 -m unittest discover -s tests -q
python3 tests/verify_install.py --previous-ref origin/main
```

The install check builds locally, installs from the wheel, reopens an earlier source checkout's task database, and checks preview, cancellation, history and the disabled Worker. GitHub CI replays the frozen M6 comparison when its inputs change. Existing M6.2 evidence remains the reference for unchanged inputs.

Validate packaging, forced exits, revocation, idempotent callbacks and completion. An authorized natural-limit trial must record the exact checkpoint, reset evidence, account scope, fresh observation, one same-Thread Turn and original independent completion. Existing release and unattended activation gates remain separate. Keep authenticated dispatch disabled until explicitly approved for that stage. [Live gates](live-validation-gates.md)

### Offline candidate result

The candidate passed all 513 offline regressions in a network namespace. The installed-wheel check used state from the prior checkout and verified status, cancellation and audit history from the wheel, the project preview, and a disabled Worker that left an absent database untouched. The candidate has no changes to the frozen M6.2 inputs or prior evidence. No authenticated task, quota read or systemd timer was started for this check. Natural-limit recovery and unattended activation retain their live gates.

## Daily-use stabilization

Validate cancellation and ambiguous effects during real work, same-boot scheduling failures and supported host lifecycle events. Use a matched native Codex comparison to determine which remaining responsibilities can be delegated. Publish only the tested support matrix and release scope. Forecasting and additional agents can follow the Codex-first MVP.
