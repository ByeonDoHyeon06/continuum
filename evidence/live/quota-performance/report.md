# Codex cold and resident quota observation

**Measurement completed. Quota Observation and Integrated Continuity remain open.** The isolated Linux run used Codex CLI 0.172.0, file-based ChatGPT authentication through a private read-only mount, 10 fresh App Servers and 30 read-only quota RPCs. There were zero model Turns, zero driver retries and no credit or paid API operations. The test homes were separate from the user's active sessions. All App Servers exited normally. The existing [Phase A report](../phase-a/report.md) and its raw evidence are unchanged.

The [sanitized data](pilot.json) came from driver commit `8864c553bdd768e20857a26383d9e3b7289c04b2`, SHA-256 `37e894edc5ec0b8a09fdee525ea153679a0904dfed6ad256d7706d1b4c49d6de`. It ran in **221.539 s** against a 600 s limit. Each arm used five cold reads and held the fifth server open for ten additional warm reads. Warm reads started at least ten seconds after the previous reply. Default reads ran first, followed by detail-excluded reads. The arms used the same machine and account in sequence, with one warm process per arm. The sample describes observed latency and cannot establish causation or tail latency.

## Timing and resources

| Measurement | Default | `excludeResetCreditDetails=true` |
| --- | ---: | ---: |
| Cold spawn → initialized, median | 162.6 ms | 150.4 ms |
| Cold spawn → quota response, median | 1,424.0 ms | 1,138.9 ms |
| Cold quota RPC, median (range) | 448.0 ms (426.7–675.1) | 204.1 ms (188.6–261.7) |
| Warm quota RPC, median (range) | 436.2 ms (407.3–521.5) | 231.4 ms (192.2–1,334.1) |
| CPU during Cold / Warm quota RPC, median | 20 / 20 ms | 20 / 10 ms |
| Cold-only App Server lifetime CPU, median (four processes per arm) | 296.1 ms | 243.6 ms |
| Resident idle CPU per 10-second gap, median / max | 5 / 10 ms | 5 / 10 ms |
| Resident gap-end RSS, median | 102,422 KiB | 99,780 KiB |
| Cold / Warm reply RSS, median | 103,044 / 103,004 KiB | 102,208 / 100,284 KiB |
| Warm RSS high-water mark, median at reply sampling | 104,796 KiB | 101,528 KiB |
| Shutdown, median | 13.4 ms | 11.9 ms |

The cold-to-response timer includes startup and the ChatGPT account check. The RPC timer starts immediately before the quota request. CPU and RSS come from the local Linux App Server process. The kernel reports CPU in ticks, and each RSS high-water sample covers the process lifetime up to that point. Driver CPU across both arms was 0.110 s. The excluded-details path skips a separate detail lookup and can still return reset-credit metadata in the main usage response. [Pinned 0.172.0 account processor](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/app-server/src/request_processors/account_processor.rs#L1205-L1307)

## Events, faults and scope

- All 30 replies reported a 300-minute primary window, a 10,080-minute secondary window and an ordinary-use permission flag. The public evidence omits usage percentages, exact reset times, account and meter identities and individual permission values. The response inventory does not establish every limit applicable to a particular model or Thread. Provider measurement age, precision, natural reset behavior and exact remaining tokens remain unknown.
- The trial observed one `account/updated` on each fresh server and zero `account/rateLimits/updated` events. Only event-type counts were collected. The pinned handler emits the sparse quota notification when a token-count event carries a rate-limit snapshot. Quota and token usage can arrive independently. This sample provides no event delivery evidence for ordinary Turns or resets. [Pinned 0.172.0 event handler](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/app-server/src/bespoke_event_handling.rs#L1666-L1695)
- The driver stops on timeout, clean or partial EOF and wrong response ID without retransmission. Offline tests exercise missing replies, EOF, incorrect IDs, notification parsing and rejection of model Turns. The real sample encountered zero timeouts, disconnects and unexpected responses. Fault injection was offline.

Use the detail-excluded shape for the next short shadow pilot. Its median was lower in these samples, and one warm outlier was slower than every default sample. Resident memory was roughly 100 MiB. Prefer short operator-started observation windows while notification completeness and unattended costs remain unverified. The [integrated validation plan](../../../docs/design/codex-integrated-validation-plan.md) retains the M6.2 no-go and all live exit criteria.

The measurement driver is reproducible with separate authorization and a new evidence path.

```sh
python3 -m experiments.live.quota_pilot --run-approved --evidence /tmp/continuum-new-quota-pilot.json
```
