# M5.5 — Hosted surfaces and API-backed agents

Review date: 2026-12-05. Documentation research only, under the M5 offline disposition. No credentials, model requests, browser automation, scheduler registration or live probes. Documented features are not verified Continuum capabilities. Do not infer unsupported-by-provider solely from absence of evidence; unsupported here means excluded from the proposed Continuum integration.

## Consumer hosted surfaces

| Surface | Publicly documented | Missing evidence for Continuum | Disposition |
| --- | --- | --- | --- |
| ChatGPT chat / Work | Usage limits and native scheduled tasks; eligible partner apps may use explicitly shared plan usage | External exact-task attachment, complete quota/reset telemetry, settled effects, safe stop and same-session restart under the same settings | Manual/native UI only; external orchestration not supported by Continuum |
| Claude chat / Cowork | Plan usage limits and native cloud schedules | External exact-session control, full quota windows, source quiescence and native scheduler ownership | Manual/native UI only |
| Gemini Apps | Compute-based limits, native task schedules and scheduled actions | External exact-session attachment, full quota/authority evidence, safe stop and restart | Manual/native UI only |

A schedule that starts a new task is not a continuation receipt for the existing one. Native scheduling is a user-facing alternative, not a declaration that Continuum's native mode requirements are satisfied. No scraping, browser click automation, private endpoints, cookie reuse, credential extraction, automatic paid usage, provider/account switching or model fallback. Do not convert chat URLs into API session IDs. No hosted adapter or execution path is added.

Official sources:
- [ChatGPT scheduled tasks](https://help.openai.com/en/articles/10291617-scheduled-tasks-in-chatgpt), [usage limits](https://help.openai.com/en/articles/20001625-understanding-chatgpt-and-codex-usage-limits), [eligible partner app usage](https://help.openai.com/en/articles/20001542-using-your-chatgpt-plan-in-other-apps-and-sites), [API credits](https://help.openai.com/en/articles/20001626-api-credits-benefit-for-eligible-chatgpt-subscriptions).
- [Claude usage limits](https://support.claude.com/en/articles/11647753-how-do-usage-and-length-limits-work), [Cowork](https://support.claude.com/en/articles/13345190-get-started-with-claude-cowork), [separate API billing](https://support.claude.com/en/articles/9876003-why-is-claude-api-usage-billed-separately-from-my-paid-claude-plan).
- [Gemini Apps limits](https://support.google.com/gemini/answer/16275805?hl=en), [task schedules](https://support.google.com/gemini/answer/17094710), [scheduled actions](https://support.google.com/gemini/answer/16316416).

## API-backed agents (new, separately authorized tasks only)

| API surface | Documented primitives | Important gap | Research disposition |
| --- | --- | --- | --- |
| OpenAI Responses API | Background response ID, retrieve/cancel, stream cursor, previous response lineage; rate-limit headers | A canceled response cannot be assumed restartable; retained context and tool state may differ; rate/credit limits and side-effect reconciliation | Strong candidate for explicit request-scoped integration |
| Claude Messages API | Client-owned history, streaming stop reasons, rate-limit headers and retry hints | Stateless request is not a resumable native process; partial tool input and ambiguous dispatch | Candidate for controller-owned checkpoint at settled boundaries |
| Claude Managed Agents | Versioned agent, persistent session and event history, idle checkpoint, interrupt event | Interrupt is not necessarily tool quiescence; budget, agent version and native workflow ownership | Strong candidate for stateful integration after separate review |
| Gemini Interactions API | Interaction ID, background polling/stream reconnection, previous interaction lineage, project-scoped rate limits | Model-specific capabilities, storage/retention, multiple rate/spend buckets, settled external effects | Strong candidate for explicit request-scoped integration |

API quota is not consumer subscription allowance. Even eligible subscription/API credit benefits do not imply a shared quota or authority to move a web task. Separate identities, project/workspace, billing and spend opt-in; never silently enable paid fallback. Retry hints are lower bounds, not proof of eligibility. Reject unknown coverage, stale observations and mismatched account/model/project; keep rate, spend, context and task budgets separate.

Sources:
- [OpenAI background](https://developers.openai.com/api/docs/guides/background), [conversation state](https://developers.openai.com/api/docs/guides/conversation-state), [rate limits](https://developers.openai.com/api/docs/guides/rate-limits), [errors](https://developers.openai.com/api/docs/guides/error-codes).
- [Claude Messages](https://platform.claude.com/docs/en/build-with-claude/working-with-messages), [stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons), [rate limits](https://platform.claude.com/docs/en/api/rate-limits), [Managed Agents overview](https://platform.claude.com/docs/en/managed-agents/overview), [session operations](https://platform.claude.com/docs/en/managed-agents/session-operations), [events](https://platform.claude.com/docs/en/managed-agents/events-and-streaming), [secure deployment](https://platform.claude.com/docs/en/managed-agents/secure-deployment).
- [Gemini Interactions](https://ai.google.dev/gemini-api/docs/interactions), [background execution](https://ai.google.dev/gemini-api/docs/background-execution), [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits), [API pricing](https://ai.google.dev/gemini-api/docs/pricing).

## Future integration acceptance design (not authorized for live execution)

1. Register a new request contract and explicit API billing/data-retention/authority envelope. Pin API version, model, effective settings, tenant/project and exact remote identity; no automatic fallback. Start only on approved test budget.
2. Persist intent before any side-effecting create/send call; use supported idempotency or exact identity lookup when available. A lost create acknowledgement without a trustworthy reconciliation path must block, not submit again.
3. Persist ordered event cursor and result/effect receipts. Stream reattachment is transport recovery, not restarting inference. Duplicate and missing events must be detectable. Keep tool execution ownership fenced independently of model status.
4. Stop new tool dispatch at a safe boundary, reconcile in-flight effects and verify quiescence before checkpointing. Cancel/interrupt or idle alone cannot certify settlement. If retention expires or exact context cannot be recovered, block.
5. Recheck all applicable quota windows and spend caps through documented interfaces; schedule within original attempt/deadline limits only when current evidence is sufficient. No periodic model calls solely for telemetry.
6. Resume only exact approved logical request and criteria. For stateless APIs, reconstruct only approved full history and settings; label new inference separately from stream reconnect. For stateful APIs, use exact response/interaction/session lineage; never assume arbitrary web-chat continuation.
7. Independently verify final artifacts and criteria. Exercise timeout before receipt, partial stream, duplicate event, stale wake, concurrent worker, ambiguous tool effects, rate/spend exhaustion, cancellation, context expiry and version/config drift. Compare token/latency overhead and output quality against native continuation; document negative results.

Prefer existing CLI verification over new API adapters until the original live gates pass. API surfaces above are research candidates, not new v1 dependencies or verified support. Hosted and custom API integration implementation is deferred; no new transport, mock capability promotion or scheduler. M5.6 offline packaging remains the next authorized slice after review.
