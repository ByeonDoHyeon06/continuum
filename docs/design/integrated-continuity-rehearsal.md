# Integrated Continuity rehearsal

## One initial approval

The existing `run-native` preview binds the request, Git commit and workspace, writable scope, read-only context, model and effort, execution profile, and independent acceptance checks. The Experimental opt-in adds a total task lifetime and separate consent for at most one initial hint read, one scheduled post-hint read, and one Canary Turn. The two reads have separate allowances and a combined ceiling of two. The task Turn cap includes the proposed Canary. A natural limit on the final allowed Turn leaves no continuation slot.

```sh
python3 -m continuum run-native --preview 'Improve the operator status diagnostic.' \
  --change continuum/operator.py \
  --require-text continuum/operator.py='approved diagnostic text' \
  --test test_operator.py --max-turns 2 --seconds 120 \
  --experimental-continuity --task-ttl-seconds 28800 \
  --allow-initial-quota-read --allow-quota-read --allow-canary
```

The command illustrates the approval shape. The authenticated CLI currently rejects integrated execution. The protocol fixture uses the same Native Runtime and SQLite request record. The foreground deadline bounds native requests and verification. The separate absolute task expiry ends delayed observation and Canary consent. Read-only consent can be granted separately. Status displays both deadlines, remaining allowances, the next observation, the last durable result, and manual recovery. A fixture result leaves the managed task in manual recovery.

## Checkpoint, reservation and callback

1. Verify an exact terminal `usageLimitExceeded` on the owned Thread and Turn, with settled native receipts and a verified Git manifest. Persist the existing checkpoint and shut down the foreground Controller and App Server.
2. Match an independent account-routing receipt and the original credential and settings binding. A recent denied account Advisory sample with a valid future hint skips the initial read. Otherwise, consume any explicit initial allowance in SQLite before opening the read. A missing match, failed or uncertain reply, or unusable hint leaves no reservation. With separate scheduled-read consent, project one SQLite Wake 60 seconds after the latest known full-window hint. Clamp expiry to the earlier of the task expiry and six minutes after the hint.
3. Use the existing read-only systemd projection. The callback checks boot and clock continuity, the exact Wake and read Lease, checkpoint, scope, account and sample. It retires the Wake before opening the quota reply. Expiry, cancellation, scope drift and duplicated or uncertain callbacks cannot create another allowance.
4. Persist account Advisory and its audit digest in the existing Shadow and task journal. Provider measurement time, model applicability, and exact remaining tokens stay unknown. A known or unresolved provider denial closes the attempt. Advisory has no executable eligibility.

The rehearsal renders the systemd user units and exercises their callback in a fresh process. It reads local fixture replies. It installs no timer, opens no authenticated quota transport, and sends no model request. [Fixture reproduction and evidence](../../evidence/live/native-workspace/integrated-rehearsal.md)

The separately authorized live synthetic timer fired once and failed before its Advisory RPC. The worker could not locate Codex in the service environment. The corrected launcher pins the executable and auth provenance and verifies both before opening the account reader. The successful end-to-end path still needs a new live timer authorization. [Scheduled Advisory evidence](../../evidence/live/scheduled-quota/advisory-first.md)

## Proposed Experimental Canary policy

The strict automatic resume gate retains its own verified eligibility requirement. A separately approved Experimental Canary policy would require a natural-limit checkpoint, the exact idle Thread, unchanged account, workspace and settings, a fresh account observation after the reset hint, no explicit or unresolved denial, and unspent initial consent. A remaining task Turn must fit within the overall approved Turn budget. Unknown provider measurement time, model applicability, and exact remaining tokens stay unknown.

Consume the one attempt before the provider request. Confirm the exact newly started Turn, terminal completion, idle Thread, settled effects, and independent workspace and test checks against the original request. Provider refusal, missing or ambiguous receipts, unexpected effects, or failed completion close the attempt without replay. The file-only rehearsal checks fixture terminal and edit receipts, scoped final files and unittest output after recording consumption. It leaves the original checkpoint in manual recovery and creates no executable Lease. Live activation and the actual Canary request need separate approval.

### Activation work and decisions

- Verify a real natural limit on legitimate development work with complete native receipts. Preserve the exact Thread, workspace and checkpoint across Controller release and validate them again using the same installed Codex, original auth provenance, model and permission profile.
- Revalidate the repaired one-shot service with a matching account and a persisted post-hint Advisory. Separately verify natural-reset evidence and nominate a permitted observation window. An elapsed hint establishes timing and leaves provider availability unknown.
- Approve the Canary-specific wall-time and independent verification limits and how a late terminal denial or unknown effects are presented. Reject a current explicit denial and an unresolved prior denial. An absent permission value can be considered only under an explicitly approved Experimental policy when there is no outstanding denial. Exact provider sample time, model-to-meter applicability and remaining tokens stay unknown.
- Implement and verify the authenticated path from the one durable reservation to the exact remaining-work native Turn. The current read Lease cannot send it. A one-shot grant must be fenced before provider I/O so process loss or a missing response cannot replay it. Require terminal settlement and the original completion checks before marking success.

## Development scope verification

The unsigned, network-isolated Codex 0.172.0 preflight verified the effective named profiles, native command execution with the fixed system ripgrep binary, inside-subtree writes, read-only dependency and verifier paths, protected Git metadata, and outside-file read denial. The PATH-selected launcher binary was inaccessible. Model-controlled invocation of an approved command subset remains unverified. [Unsigned preflight](../../evidence/live/native-workspace/directory-preflight.md)

The first approved expanded development run improved private recovery guidance in the isolated `experiments/live/` subtree. It passed independent verification on the first Turn. The committed contract context and existing verification files stayed read-only. The model used its native edit tool. Model shell and selective native search remained disabled. The ordinary completion had no natural limit. [Live directory development evidence](../../evidence/live/native-workspace/directory-development.md)
