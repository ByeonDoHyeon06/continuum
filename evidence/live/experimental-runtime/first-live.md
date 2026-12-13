# First live Codex Experimental Runtime execution

## Result

**PASS for conventional completion of one approved foreground task.** Ubuntu 24.04.4 and Codex CLI 0.172.0 ran the Runtime from source commit `9a32d80eda3ef2aed3437043f3f65dc12a5affd9`. One isolated App Server used the existing ChatGPT authentication through the private read-only mount. One persistent Thread and one explicit model Turn produced [the original RECOVERY-QUICKSTART.md](RECOVERY-QUICKSTART.md), which is preserved unchanged. Model `gpt-6.2-sol` matched the approved profile. The Thread response and persisted native context both recorded unset reasoning effort, and the Thread response had unset service tier. The Runtime sent no effort override. Provider-internal values behind those defaults remain unknown.

The 120-second budget included App Server startup and shutdown. The controller performed zero automatic retries, sent zero quota RPCs and sent zero interrupt requests. No native retry notification or typed natural usage limit appeared. No additional inference was initiated. Existing authentication was used without a key, credit purchase or login refresh request. The run created a dedicated Git repository with an empty baseline commit. The approved request supplied the CLI facts as reference text instead of giving the model workspace tools. The private profile, SQLite database, native session history and draft remain available for operator inspection. No private identifiers or full rollout are published.

| Measurement | Observed |
| --- | ---: |
| CLI process wall clock | 14.30 s |
| Controller entry to SQLite registration | 1.277 s |
| Native Turn started to terminal notification on local clock | 12.525 s |
| Native recorded Turn duration | 12.542 s |
| Native recorded time to first token | 2.023 s |
| App Server shutdown | 25 ms |
| CLI subprocess tree CPU as reported by GNU time | 0.44 s user + 0.34 s system |
| Peak RSS reported by GNU time | 164,660 KiB |
| Native observed tokens | 23,290 total, 22,815 input, 475 output |
| Cached input reported within input tokens | 11,136 |
| Artifact bytes | 1,793 |

The native token counters describe this Turn. Exact provider quota charge and backend retries that would be invisible to the client remain unknown. RSS is the GNU time measurement for the command, rather than a sum of concurrent process memory. [Machine-readable measurements](first-live.json)

## Independent checks

| Acceptance item | Evidence |
| --- | --- |
| Admission and original contract | The actual CLI registered the request before dispatch. A fresh process reopened SQLite and matched the complete request and four completion criteria to the original input, then matched the request text to the single native Turn. The journal was `register → start → turn_ended → complete`. [Exact request and reference](first-live-request.txt) |
| Thread and settings | The persisted isolated native rollout matched the exact private Thread ID and terminal Turn ID held by Continuum. It contained a single Turn context with the approved model and unset effort. The Server checked the isolated configuration and the empty MCP inventory before launch. |
| Output and pending effects | A single successful native `DynamicToolCall` to `submit_artifact` supplied bytes identical to the private draft and published file. The native rollout also represented that call as one internal `exec` wrapper and matching output. The wrapper invoked the confined draft tool. No other completed tool effect was observed. The file's SHA-256 matched the SQLite completion receipt and the file was the sole checkout change. |
| Cleanup | The exact Thread was read back idle and terminal. The App Server exited with code 0 and its owned process group was empty. A fresh SQLite inspection found one completed task and zero checkpoints, pending Wakes, leases or quota checks. The runtime reported one settled effect and zero unsettled effects. |
| CLI and document accuracy | Ran the artifact's list, targeted status and private recovery commands against the real database. The completed task refused its documented revision-checked cancellation command and sent no native interrupt. Reviewed the status explanations against Runtime behavior and the offline limit/cancellation tests. The artifact correctly treats cancellation as a request, requires review of native history and uncertain effects, and confines manual continuation to the exact idle Thread, profile and settings. It avoids claiming a limit cleared. The guide is a decision checklist and does not provide a ready-to-run native profile or resume command. |

## Operator experience

Admission took one launch command after creating an owner-only state directory, a clean dedicated Git workspace and an exact request file. The CLI required `--experimental`, `--confirm`, `--db`, `--task`, `--workspace`, `--request-file`, `--target`, four `--require-text` flags, `--model`, `--effort` and `--seconds`. Used `--model gpt-6.2-sol --effort default --seconds 120`. There was no prompt, manual interaction or policy change after launch. Status, history, private recovery and the terminal cancellation refusal were separate post-run checks.

Compared with a native Codex task, the SQLite path, task name, explicit generation, dedicated workspace setup and literal criteria make this much more operator-intensive. Keep the full request, criteria, state location, revision fence, settings, budget and ownership in the durable contract. A future local preview could resolve a standard state location, prepare a dedicated worktree, allocate the ID/generation, and display the actual model/effort, target, verification and bounds for one confirmation. The same preview can accept a request and concise acceptance criteria together. Status should default to the current project's managed tasks and let cancellation resolve the displayed revision in one fenced operation. Preserve a deliberate private recovery view. These are proposals for reducing operator input.

## Boundary for further work

Retain the single-file draft path as a controlled validation surface. For a separately authorized broader task, use the native App Server to own file edits, tool execution, approvals and exact-Thread history in one managed worktree. Continuum should observe ownership, native tool and terminal receipts, worktree changes and trusted completion checks. Create a checkpoint only after proving that effects belong to the exact Turn and have settled. Keep effects outside the worktree manually reconciled until a separate experiment proves the required boundary. Avoid recreating a general-purpose tool dispatcher or native session persistence.

The Experimental Runtime's conventional-completion case passes. Live natural-limit parking in this Runtime and its active-turn cancellation and recovery path still have separate evidence requirements. Earlier controlled stop, restart and schedule evidence remains scoped to its own experiments. A supported MVP still needs the existing live Quota Observation and Integrated Continuity evidence, reviewed recovery/admission policy, separately authorized live Canary or alternative, and supported installation and lifecycle handling. M6.2 remains NO-GO. Automatic resume and proactive prediction remain disabled.
