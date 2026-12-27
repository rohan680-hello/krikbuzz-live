# AI usage log

## Runtime AI

The provider is Google Gemini through its OpenAI-compatible chat completions API. The configured model is `gemini-3.1-flash-lite`. Only the primary receives the API key.

| Event | Input to model | Output accepted | When unavailable |
| --- | --- | --- | --- |
| Commentary | Nine possible outcomes and allowed styles | Nine choices among three factual line formats | Immediate local wording |
| Ask the match | Question and allowed intent labels | Top scorer, score, rate, wickets, target, last delivery or unknown | Local patterns or refusal |
| Fan chat | Message and safety instructions | SAFE or BLOCK | Configured service rejects unverified messages with 503 |
| Innings recap | Five server-computed facts | Three distinct indices | Three local facts |

The same cached model decisions serve every fan. Each ball uses its actual batter and outcome. Gemini is not called once per delivery. Invalid output cannot add a new numerical statistic. Intent mistakes are possible. Local filtering also rejects obvious abuse with HTTP 422. Without a configured key, basic chat filtering and local answers remain available.

## Verification record

- **27 December 2026, local Gemini demo.** The first attempt received HTTP 400. After fresh hidden input the real provider passed the five startup checks for commentary, abusive chat, safe chat, the known top scorer and three highlights. No production URL was involved.
- **27 December 2026, regression tests.** Controlled responses tested provider rejection, redaction, quota persistence, throttling and delayed commentary during WebSocket delivery. These tests consume no real Gemini credits.
- **Competition deployment.** Pending live verification. A configured key alone does not demonstrate successful AI responses.

Defaults allow five requests per rolling minute, 100 per rolling day and at most 30 summary attempts within that daily budget. These are local safeguards. Check the project's actual Google tier and quotas. The app stores request timestamps, purposes and cooldowns. Provider prompts, responses and credentials are excluded from this document. Chat messages are public and stored in the match database. Do not submit sensitive information.

## Development assistance

ChatGPT/Codex helped implement and review the Python server, browser client, model guardrails, tests, packaging and documentation. The repository contains the implementation and reproducible checks. See [test evidence](TEST_RESULTS.md) for measured results and limitations.
