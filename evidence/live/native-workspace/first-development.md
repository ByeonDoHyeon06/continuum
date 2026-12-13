# First live native development attempt

## Result

**Rejected before model execution.** Ubuntu 24.04.4 and Codex CLI 0.172.0 ran the reviewed PR #36 head `c06e26bcb864bfaf30f2d1e122d285981f0f4188`. The attempt used the existing ChatGPT authentication, one disposable Git checkout with no remotes, and the exact approved preview. The preview selected `gpt-6.2-sol` and an unset effort, authorizing only the existing source and test files and the named test suite. The wall budget was 120 seconds and the test budget was 15 seconds. [Approved request](first-development-request.txt)

The App Server returned a `thread/start` response and passed the expected bound sandbox, named edit profile, workspace-root and approval checks. Before storing the Thread binding or issuing a Turn, Continuum detected a byte change to the isolated Codex profile and refused with `profile-file-changed:config.toml`. The final model/effort comparison and durable Thread registration occur after that guard. Their live acceptance conditions remain unverified. There was no native rollout to inspect after shutdown.

| Measurement | Observed |
| --- | ---: |
| CLI process wall time | 2.03 s |
| Controller entry to `thread/start` submission | 1.418 s |
| App Server shutdown | 19 ms |
| CLI process CPU measured by GNU time | 0.53 s user + 0.57 s system |
| Peak RSS measured by GNU time | 137,772 KiB |
| Thread-start requests | 1 |
| Model Turns, test commands, quota RPCs, interrupt requests and retries | 0 each |

The App Server exited normally with code 0. Its owned process group was empty. The Git checkout remained clean at the previewed commit and the verification scratch directory was removed. Reopening SQLite found no registered task, binding, journal entry, lease, Wake, checkpoint or quota check. No operation was unsettled and no natural limit was observed. This run provides no edit, regression-test, new-field or natural-limit evidence. The [conditional cancellation run](active-cancellation.md) was skipped. [Machine-readable evidence](first-development.json)

## Cause

Rebuilt the generated profile locally from the same inputs and compared it with the file left by Codex. The bytes were identical up to one appended TOML section.

```toml
[projects."<managed-workspace>"]
trust_level = "trusted"
```

This was the only semantic TOML change. The sandbox/profile definitions and the environment file matched the generated expectations. The file changed after the initial profile snapshot and by the post-`thread/start` integrity gate. Continuum therefore applied its existing exact-byte policy and stopped. The added trust entry is meaningful to configuration loading. It should not be ignored solely because this checkout is disposable.

A candidate follow-up is to establish the expected, exact-path trust state for the disposable checkout before pinning the profile, then reread and verify the effective permissions, MCP, instruction sources, network and approval settings before any Turn. Reject all unrelated drift and retain the byte-integrity check. This attempt made no code or policy changes and used no second authenticated start.

## Operator experience

The actual noninteractive launch used one preview and one matching approval digest. The operator supplied the request, two approved paths and their completion markers, the test filename, the minimum test count, and the explicit retained model/effort and 120-second bounds. The experiment also supplied a private DB override to isolate its evidence. In the ordinary default flow, Continuum selects the state directory and DB, task ID, generation, checkout from the committed source, and file hashes internally. It derives model and effort from local settings when available, while the preview exposes the selected values. The experiment retained the exact previously approved values.

Compared with starting an ordinary Codex task, repeated path and literal arguments plus the test filename/count are the main additional inputs. A future opt-in project default for the test selector and an approval preview derived from the request's declared file scope could reduce repeated flags. The operator should still see and approve the exact scope and test before any Turn. The rejection was explicit in the run report. The CLI had printed a candidate task ID before registration, so it would help to distinguish that temporary identifier from a persisted task after a preflight refusal. These are usage findings and improvement candidates only.
