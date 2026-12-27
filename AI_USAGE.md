# AI usage log

## Local Gemini configuration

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
- **27 December 2026, Azure with Groq.** Verified generated commentary, model moderation (200 and 422), a grounded top scorer answer and a model-ranked three-highlight recap. See [public checks](TEST_RESULTS.md).

Defaults allow five requests per rolling minute, 100 per rolling day and at most 30 summary attempts within that daily budget. These are local safeguards. Check the project's actual Google tier and quotas. The app stores request timestamps, purposes and cooldowns. Provider prompts, responses and credentials are excluded from this document. Chat messages are public and stored in the match database. Do not submit sensitive information.

## Development assistance

ChatGPT/Codex helped implement and review the Python server, browser client, model guardrails, tests, packaging and documentation. The repository contains the implementation and reproducible checks. See [test evidence](TEST_RESULTS.md) for measured results and limitations.

## Groq deployment on the existing Azure VM

On 27 December 2026, the VM's public egress was independently reported in Jakarta, Indonesia. Both Google endpoints returned a location-related FAILED_PRECONDITION. The original Gemini key was kept separate and was never used with Groq.

The Groq configuration uses the OpenAI-compatible endpoint with openai/gpt-oss-20b. The live primary uses the following strategies.

- Commentary uses a generated batch of nine short captions. A validator checks the batter placeholder, allowed vocabulary and outcome before accepting the batch. The service fills in the stored batter name on every ball and refreshes the batch every six hours. A generated caption has commentarySource equal to groq-generated. Each ball does not require a new provider request.
- A moderation rejection has HTTP 422 and X-Moderation set to model when the provider blocks a message. Local word-filter rejections do not get this marker. Accepted messages include the moderation source. Provider outages fail closed.
- The ask endpoint includes the scorecard sequence and an ai flag. A model determines the intent and the server formats the answer from that snapshot. Local or overridden intents do not get AI credit.
- For innings recaps the model ranks three distinct facts from five calculated by the server. Only a validated selection is marked as AI. The immediate local recap has ai set to false.

The overlay limits attempts to 8 per rolling minute, 85 per rolling day and 30 summaries within the daily total. Quota is finite. Later innings may have only a local recap and configured moderation may temporarily reject chat with 503. Provider plans and actual quotas vary. Review https://console.groq.com/docs/rate-limits before changing the budget.

Never commit .env.groq. It contains only GROQ_API_KEY and must be readable only by the VM administrator. The original .env still supplies the public hostname and Web Push contact. The Groq override replaces the primary's provider key and endpoint together. The existing VM uses a staged build at /opt/krikbuzz/candidate and a separate release overlay. Do not run the base Compose file alone to update this VM.
