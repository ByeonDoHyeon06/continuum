# First live Experimental Continuity development task

**Normal completion in one foreground Turn on December 15, 2026.** The task addressed a missing approval-preview field. The Runtime already reserved a consented Canary slot, but its preview showed the total Turn cap without showing the foreground limit. The native change makes that split visible with `foreground_turn_limit`. The candidate stays in the managed checkout and the [review patch](first-integrated-candidate.patch).

## Scope and acceptance fixed before execution

- Base `1332ac3db91f2a5d5c55b0d70cfcf0987f3e2a6e` of PR #39, one managed Git checkout, one persistent Thread, and a single writable file, `experiments/live/native_workspace.py`.
- Codex CLI 0.172.0, GPT-6.2-Sol, unchanged unset reasoning effort, and the existing ChatGPT authorization. Network, model shell, external changes, approvals, automatic commit and push were excluded.
- Foreground limit 180 seconds. Total cap two requested Turns with one slot reserved for a possible later Canary. Task lifetime 612,000 seconds (7 days, 2 hours) includes the 7-day and 5-hour windows plus scheduling margin. The initial hint read and post-hint scheduled read are separately capped at one each and 30 seconds per read. Canary execution is disabled.
- The immutable local unittest command must pass all 14 tests. The separately prepared [four-case verifier](first-integrated-verifier.py) checks that the live preview shows one foreground slot with Canary consent and two without it. It checks field absence for ordinary Native Runtime and offline rehearsal, and checks the real runtime limit for all four. Before the live Turn, both live preview cases failed for the expected missing field. The existing runtime limits and the other two cases were correct.

## Actual CLI command

Run the following from the recorded source revision. Use a fresh private directory if separately authorized to run the case again. The original run used a private state directory outside the source checkout. The [request text](first-integrated-request.txt) and the preview digest bind the invocation.

```bash
state_dir=/absolute/private/first-integrated-state
request=$(cat evidence/live/native-workspace/first-integrated-request.txt)
args=(run-native "$request" --db "$state_dir/tasks.db"
      --change experiments/live/native_workspace.py
      --require-text experiments/live/native_workspace.py=foreground_turn_limit
      --test test_experimental_runtime.py --min-tests 14
      --model gpt-6.2-sol --effort default --max-turns 2 --seconds 180
      --experimental-continuity --activate-continuity-observation --task-ttl-seconds 612000
      --allow-initial-quota-read --allow-quota-read --allow-canary)

python3 -B -m continuum "${args[@]}" --preview > "$state_dir/preview.json"
approval=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["approval"])' "$state_dir/preview.json")
python3 -B -m continuum "${args[@]}" --approve "$approval"
```

The Controller invoked the read-only validator once with `/usr/bin/python3 -B -m unittest discover -s tests -p test_experimental_runtime.py` inside the managed checkout. Run the independent preview verifier with the candidate checkout as its positional argument. That verifier opens no App Server.

## Independent review and result

- SQLite reopened with `register → start → turn_ended → complete`. The persisted original request, settings, objective checks and consent matched the preview. The Codex rollout independently matched the exact Thread, start and terminal Turn. It contained one completed native patch call and its corresponding settled file-change receipt. No other file change, test modification, remote or uncommitted generated file was present.
- One immutable local test command passed all 14 tests. All four independent preview cases passed afterward. Comparing base and candidate against the same repository and preview inputs also confirmed all original fields, scopes, task paths and approval digests remained identical. The new value and the Runtime cap share the same calculation. The new display value is excluded from the canonical approval input because the total cap and reserved consent already bind its value.
- Runtime 21.717 seconds, full CLI wall time 21.90 seconds. The native Turn began 2.007 seconds after runtime start and reached terminal state at 19.351 seconds. Codex reported 44,224 cumulative tokens. Exact quota charges and provider-internal invocation counts remain unknown. The Controller observed zero retry signals and submitted no second request.
- App Server exited normally with an empty process group. The Controller exited and both local ownership locks were released. No unsettled effects, checkpoint, Wake, Lease, timer or quota check remained. There was no natural usage limit, so the run used zero quota RPCs and zero Canary Turns.

The run verifies an ordinary development completion through the authenticated Integrated Continuity opt-in. Natural-limit capture and the post-hint Advisory callback on a real native checkpoint remain unverified live. The earlier separate synthetic-Wake Advisory run remains valid for its measured scope. [Redacted result](first-integrated.json) · [Synthetic-Wake Advisory evidence](../scheduled-quota/advisory-retry.md)
