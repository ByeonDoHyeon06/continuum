# Second live Codex Execution Control trial

**PASS for the specified injected-signal fixture.** A completed once, Codex stopped the original turn, the same persisted thread was reopened after the App Server restarted, and only B remained. The verified original completion criteria were met. Broader Execution Control and Integrated Continuity remain open.

[Sanitized trial record](second-trial.json). The executed driver was committed as `3eeb182ef2d535d3a6047a10ed04bd86bf84e163` with SHA-256 `12d2770662aad46cddc19aa43802fb9aafa6cdfbd6c99dc61f888cd165909525`. The [first failed trial](first-trial.md) and [its original data](first-trial.json) are unchanged.

| Check | Observed result |
| --- | --- |
| Authorization and cleanup | One independently owned persistent thread. Two explicit model turn requests, one exact interrupt, zero controller retries, and **12.683 s** total. Both App Server lifetimes ended normally. The disposable test profile used existing ChatGPT authentication through a private read-only mount. |
| Safe fixture stop | A's committed write and completed tool item preceded the interrupt. The matching turn was terminal in **14.296 ms** and native history corroborated idle state in **19.770 ms**. The driver observed the quiet window before checkpoint and no unresolved writable fixture operation. |
| Native and managed recovery | Exact-ID `thread/resume` returned in **32.798 ms**. Restart to verified native history took **0.980 s** and restart to verified managed checkpoint and binding took **0.980 s**. The original request, old terminal turn and completed A were recovered. |
| Execution binding | All 13 tracked fields matched, including model `gpt-6.2-sol`, configured effort and tier, policy/reviewer, sandbox, profile provenance, cwd and both ordered path lists. Both test configuration files matched exact bytes. Null effort/tier means no configured override. The run did not independently attest the backend's defaults. |
| Checkpoint | Checkpoint digest, original request/turn binding, workspace directory identity, operation receipt and A bytes were verified before the one-shot continuation dispatch. The native process restarted. The controller process retained the trusted digest throughout. |
| Original completion | The driver required the final native reply `DONE` and independently checked two exclusive committed effects, exactly one successful A on the first turn and one B on the second. It verified test-directory membership, exact `A\n` and `B\n` file bytes, and the durable per-step intent/receipt hashes. The write timeline records A then B once each. Duplicate calls and unexpected tool requests were both zero. |
| Model token counters | The final cumulative thread counter reported **32,840** total, **32,746** input, **94** output, **21,504** cached input and **0** reported reasoning output. The latest first-turn cumulative observation was **10,806**. These are observations at different times. Do not add them or equate their difference to billing. Exact billed tokens, quota change, internal request count and transport retries remain unknown. |

## What changed

The [source and offline evidence](binding-analysis.md) reproduces the default local environment attaching on native resume and changing `runtimeWorkspaceRoots` from empty to the test cwd. The corrected temporary profile disables that default before either process starts. The driver compares the full binding and reports failing fields or predicates. It does not treat environment attachment as an equivalent representation. The first run's combined error still cannot identify its exact failing operand retrospectively.

The offline suite passed **369 tests** before the single live run. The native signed-out comparison generated no provider model turns. Both preflights used network isolation. The live run was not repeated.

## Remaining gates

The fixture used a single injected pause, controller-mediated local writes and two normally terminated App Servers. The run does not cover actual quota decisions, automatic wake or resume, repeated real cycles, external operations, hard crashes, restart of Continuum itself, or a matched comparison with native resume/Goals.
