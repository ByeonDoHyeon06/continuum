# Integrated Continuity rehearsal

## One initial approval

The existing `run-native` preview binds the request, Git commit and workspace, writable scope, read-only context, model and effort, execution profile, and independent acceptance checks. The Experimental opt-in adds a total task lifetime, explicit consent for one quota read, and separate consent for at most one Canary Turn. The task Turn cap includes the proposed Canary. A natural limit on the final allowed Turn leaves no continuation slot.

```sh
python3 -m continuum run-native --preview 'Improve the operator status diagnostic.' \
  --change continuum/operator.py \
  --require-text continuum/operator.py='approved diagnostic text' \
  --test test_operator.py --max-turns 2 --seconds 120 \
  --experimental-continuity --task-ttl-seconds 28800 --allow-quota-read --allow-canary
```

The command illustrates the approval shape. The authenticated CLI currently rejects integrated execution. The protocol fixture uses the same Native Runtime and SQLite request record. The foreground deadline bounds native requests and verification. The separate absolute task expiry ends delayed observation and Canary consent. Read-only consent can be granted separately. Status displays both deadlines, remaining allowances, the next observation, the last durable result, and manual recovery. A fixture result leaves the managed task in manual recovery.

## Checkpoint, reservation and callback

1. Verify an exact terminal `usageLimitExceeded` on the owned Thread and Turn, with settled native receipts and a verified Git manifest. Persist the existing checkpoint and shut down the foreground Controller and App Server.
2. Match an independent account-routing receipt and the original credential and settings binding. A recent denied account Advisory sample supplies the reset hint. With explicit read consent, project one SQLite Wake 60 seconds after the latest known full-window hint. Clamp expiry to the earlier of the task expiry and six minutes after the hint.
3. Use the existing read-only systemd projection. The callback checks boot and clock continuity, the exact Wake and read Lease, checkpoint, scope, account and sample. It retires the Wake before opening the quota reply. Expiry, cancellation, scope drift and duplicated or uncertain callbacks cannot create another allowance.
4. Persist account Advisory and its audit digest in the existing Shadow and task journal. Provider measurement time, model applicability, and exact remaining tokens stay unknown. A known or unresolved provider denial closes the attempt. Advisory has no executable eligibility.

The rehearsal renders the systemd user units and exercises their callback in a fresh process. It reads local fixture replies. It installs no timer, opens no authenticated quota transport, and sends no model request. [Fixture reproduction and evidence](../../evidence/live/native-workspace/integrated-rehearsal.md)

## Proposed Experimental Canary policy

The strict automatic resume gate retains its own verified eligibility requirement. A separately approved Experimental Canary policy would require a natural-limit checkpoint, the exact idle Thread, unchanged account, workspace and settings, a fresh account observation after the reset hint, no explicit or unresolved denial, and unspent initial consent. A remaining task Turn must fit within the overall approved Turn budget. Unknown provider measurement time, model applicability, and exact remaining tokens stay unknown.

Consume the one attempt before the provider request. Confirm the exact newly started Turn, terminal completion, idle Thread, settled effects, and independent workspace and test checks against the original request. Provider refusal, missing or ambiguous receipts, unexpected effects, or failed completion close the attempt without replay. The file-only rehearsal checks fixture terminal and edit receipts, scoped final files and unittest output after recording consumption. It leaves the original checkpoint in manual recovery and creates no executable Lease. Live activation and the actual Canary request need separate approval.

## Development scope verification

The unsigned, network-isolated Codex 0.172.0 preflight verified the effective named profiles, native command execution with the fixed system ripgrep binary, inside-subtree writes, read-only dependency and verifier paths, protected Git metadata, and outside-file read denial. The PATH-selected launcher binary was inaccessible. Model-controlled invocation of an approved command subset remains unverified. [Unsigned preflight](../../evidence/live/native-workspace/directory-preflight.md)

For a first separately approved expanded development run, improve private recovery guidance in native status when a checkpoint exists and its Controller is gone. Approve the isolated `experiments/live/` subtree and the original recorded request, provide committed contract context, and use the unchanged `tests/test_experimental_runtime.py` verifier outside the write scope. Limit the run to one Thread, two foreground Turns, 180 seconds, and one bounded independent unittest command per Turn. Keep model shell, network, Git metadata and external services outside the grant. Selectively exposing native read-only search would require a pinned executable, reviewed literal workspace-relative arguments and provider-side enforcement. Verify status semantics, scoped Git changes, exact receipts and passing tests. Record normal work completion if no natural limit occurs. A natural limit preserves the checkpoint for the separately approved integrated experiment.
