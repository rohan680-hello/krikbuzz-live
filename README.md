# Krikbuzz Live

A mobile cricket match centre for a continuously simulated India vs Australia T20. Watch every delivery, predict the next over, follow the leaderboard and ask questions about the current innings. Fans can join moderated chat and opt into wicket alerts.

[Open the live match](https://krikbuzz-live-r68demo.indonesiacentral.cloudapp.azure.com/) | [Public health check](https://krikbuzz-live-r68demo.indonesiacentral.cloudapp.azure.com/api/health)

**Local demo** · [Match centre](http://127.0.0.1:8000) · [Health](http://127.0.0.1:8000/api/health) · [Verification results](TEST_RESULTS.md)

The simulator produces a delivery every 2.5 seconds. Sequence numbers increase across innings and match loops. All scores and players are simulated.

[Architecture and data model](ARCHITECTURE.md) · [AI usage log](AI_USAGE.md) · [HTTPS deployment](DEPLOYMENT.md)

## Test login for evaluators

1. Open the match. Spectators can watch without credentials.
2. Select **Sign in → Create an account**. Enter a display name, a unique test email address and a new password of at least eight characters. Use a test-only password and avoid personal information in public chat.
3. Sign out and sign back in with those details. No shared password or public administrator account is provided.
4. Predict the next over, check the leaderboard after it ends, post a friendly message and ask the question "Who is the top scorer?" Use a second browser to observe live fan-out.

## Feature completion

| Requirement | Evidence and limitations |
| --- | --- |
| M1 · Authentication and roles | Signup, login, logout and role checks passed isolated API tests. |
| M2 · Live score | Persistent sequenced deliveries, legal-ball scoring and looping innings tested locally. |
| M3 · Real time | Two processes and Redis passed 50-client delivery and reconnect tests. All 250 public deliveries arrived in order across 50 clients. See [timing and clock correction](TEST_RESULTS.md). |
| M4 · Predictions | Next-over locking, duplicate prevention and leaderboard scoring tested. |
| M5 · Fan chat | Local rate limit, public Groq moderation verified with HTTP 200 and 422. Quota exhaustion can return 503. |
| M6 · AI | Groq generates reusable captions and classifies questions. Stored snapshots supply the answers. |
| M7 · Mobile | Responsive layout, offline reload and automated accessibility checks passed on tested views. |
| G1 and G2 | Same-host Redis fan-out and three-highlight recaps verified locally. |
| Bonuses | Firefox received a background push event. Offline score tested. Voice requires browser support. |
| Public service | Azure HTTPS and WSS verified on 27 December 2026. Availability through 31 January 2027 depends on VM health and remaining credits. |

## Quick start

Clone the repository with Git, then use Python 3.12 from the directory containing server.py. No Node build is required.

~~~sh
git clone https://github.com/rohan680-hello/krikbuzz-live.git
cd krikbuzz-live
~~~

### Windows PowerShell

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe server.py
~~~

### macOS or Linux

~~~sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python server.py
~~~

Open [the match](http://127.0.0.1:8000). Scores and commentary are public. Select **Sign in → Create an account** to predict, chat, ask questions or enable notifications. Open a second browser profile to follow the same match as another fan. Press Ctrl+C to stop.

## AI usage log

The Azure primary uses Groq with `openai/gpt-oss-20b`. It requests nine outcome-specific captions in one batch every six hours. Each delivery uses its batter and result to fill a validated caption without waiting for a network call. Look for `commentarySource` equal to `groq-generated`. The model also moderates chat, classifies questions and ranks three of five computed highlights. Check the `ai` flag on answers and summaries to distinguish model assistance from local results.

The app caps requests at 8 per minute and 85 per rolling day, including up to 30 recap attempts. When the budget runs out, scores continue, local wording and facts remain available, and unverified chat receives 503. Chat and questions can be sent to the provider. ChatGPT/Codex assisted with implementation, testing, deployment and documentation. See the [detailed usage log](AI_USAGE.md).

## Local Gemini option

Double-click **Start-AI.cmd** on Windows or run `python start_ai.py` from an activated environment. Copy a fresh key from [Google AI Studio](https://aistudio.google.com/apikey) into the hidden terminal prompt. Keep the terminal open. Visit [the AI match](http://127.0.0.1:8001) and [the verification endpoint](http://127.0.0.1:8001/api/ai/checks). This launcher uses a separate database, accounts and origin. It keeps the key in the process environment and persists only sanitized verification results.

The launcher pins `gemini-3.1-flash-lite` and `https://generativelanguage.googleapis.com/v1beta/openai/chat/completions`. Five checks use synthetic data in an isolated match to validate nine commentary choices, rejection of abuse, acceptance of positive chat, a known top scorer and three distinct highlights. Startup can consume the entire first minute's request budget.

- **Commentary** — A single background call chooses styles for nine possible outcomes. The server applies those choices to each ball's actual batter and result. Styles refresh every six hours. If no choice is available, a factual local line goes out immediately. The simulator never waits for the provider.
- **Ask the match** — The model selects a supported intent. Server code formats the answer from the latest persisted innings snapshot. Unknown intents and unsupported questions receive a refusal. Try “Who is the top scorer?”, “Run rate” and “Last ball”. Misclassification can still select an irrelevant fact.
- **Chat** — Local filtering blocks obvious abuse. With AI enabled only SAFE is accepted, BLOCK returns 422, and unavailable moderation returns 503 without publishing. Without a key the app uses a basic word filter. Chat text and questions are sent to the provider when configured.
- **Recap** — Three facts are saved at innings end. Gemini can asynchronously select three distinct highlights from five computed facts. Malformed responses leave the local recap intact.

Check [project rate limits](https://aistudio.google.com/rate-limit). The local rolling budgets count attempts, persist across restarts and do not guarantee free use. A 429 pauses requests for at least five minutes and honors longer numeric Retry-After values. Other applications sharing the Google project can consume quota.

## Architecture

~~~mermaid
flowchart LR
    Fan[Web client and service worker] -->|HTTP and WebSocket| Gateway[Caddy]
    Gateway -->|HTTP and WebSocket| Primary[aiohttp primary]
    Gateway -->|WebSocket| Replica[aiohttp replica]
    Primary -->|commit| DB[(SQLite WAL)]
    Primary -->|publish| Bus[(Redis Pub/Sub)]
    Bus -->|notify| Replica
    Replica -->|ordered replay| DB
    Primary -->|background calls and intents| LLM[Groq or Gemini]
    Primary -->|encrypted wicket event| Push[Browser push service]
    Push --> Fan
~~~

Single-process mode runs without Caddy or Redis. In two-process mode exactly one primary owns the simulator and accepts writes. The replica follows the Redis channel and checks SQLite for committed deliveries every 400 ms while subscribed. Redis also carries chat, leaderboard, commentary and recap updates. Both processes must use the same local SQLite file and channel.

### Reconnect and ordering

1. The browser saves the last 16 deliveries and reconnects with its last sequence.
2. The hub captures a committed high-water mark and registers a bounded queue in one event-loop turn.
3. One writer sends missed rows in ascending batches of 128 through that mark, then drains live events. The replica skips notifications already covered by replay.
4. A gap makes the client reconnect. A slow consumer may be disconnected and replay from storage. Chat and leaderboard refresh via HTTP.

### Cricket and predictions

Wides and no-balls add one run without advancing the legal count. Six legal balls complete an over. A wicket is a legal dismissal. The chase ends at the target, 10 wickets or 120 legal balls. The simulation omits byes, free hits, run-outs and rain adjustments.

Use the two integers in `latest.next` to identify the open prediction. The first delivery, including an extra, locks an over. One pick per user, innings and over is enforced in SQLite. Exact predictions earn 10 points, an adjacent bucket earns 3 and other picks earn 0. A partial final over is settled at innings end. The top 100 scores accumulate across repeated matches.

## HTTP and WebSocket API

Send JSON request bodies. Authenticated requests use `Authorization: Bearer <token>`. Tokens expire after seven days. Passwords are salted with scrypt. All signups receive the fan role. Match actions below use the literal prefix `/api/matches/demo`.

| Method and path | Access | Input or result |
| --- | --- | --- |
| GET /api/health | Public | {"status":"ok"} |
| POST /api/auth/signup | Public | email, name, password of at least 8 characters → token and user |
| POST /api/auth/login | Public | email, password → token and user |
| GET /api/matches | Public | matches with latest ball, summary and AI status |
| GET /api/matches/demo/balls?since=42 | Public | balls with seq greater than 42, oldest first |
| GET /api/matches/demo/leaderboard | Public | leaderboard sorted by points |
| POST /api/matches/demo/predictions | Fan | {"innings":1,"over":2,"bucket":"6-10"} |
| GET /api/matches/demo/chat | Public | Last 50 messages |
| POST /api/matches/demo/chat | Fan | {"text":"Great shot!"} · 5 accepted messages per 10 seconds |
| POST /api/matches/demo/ask | Fan | {"question":"Who is the top scorer?"} → answer |
| GET /api/matches/demo/push | Public | VAPID publicKey |
| POST /api/matches/demo/push | Fan | Browser subscription object under subscription, optional remove flag |
| POST /api/matches/demo/logout | Fan | Revoke current bearer token |
| POST /api/matches/demo/simulate | Admin | Advance one delivery |
| GET /api/ai/checks | AI launcher only | Sanitized startup checks and provider status |

Prediction buckets are `0-5`, `6-10` and `11+`. Common errors include 400 for invalid input, 401 for missing authentication, 403 for insufficient role, 409 for duplicate or locked predictions, 422 for blocked chat, 429 for rate limits and 503 for unavailable moderation or writes sent to a replica.

Connect to `/ws?matchId=demo&since=42` with ws or wss. Only ball events advance the cursor. Other types are chat, board, comment and summary. Example excerpt from a delivery after a first-ball boundary:

~~~json
{"type":"ball","seq":1,"innings":1,"team":"India","batter":"Arjun","outcome":"4","runs":4,"wickets":0,"overs":"0.1","legal":1,"rate":24,"next":[1,2]}
~~~

There is no default admin. Register an account you control, independently verify ownership and update its role through a trusted SQLite administration session. Never expose a promotion endpoint.

## Mobile, offline and notifications

The responsive page includes keyboard navigation, a skip link, screen-reader labels, live score announcements and quick links to match sections. The service worker caches the app shell. After an online visit the last saved score and recap remain readable offline. Voice questions depend on browser speech recognition and permission.

Sign in on HTTPS or localhost and select **Enable wicket alerts**. Grant permission and press the button again if prompted. The browser sends its subscription to the authenticated API. The server encrypts wicket notifications and removes expired endpoints. Disable alerts before leaving a shared device. If the browser cannot register, the app can display tab-only alerts while open. Delivery depends on OS settings, browser support and push network access.

## Tests

Activate the virtual environment and install requirements-dev.txt. A standalone Redis service is required for the real two-process test. Set TEST_REDIS_URL to a disposable Redis instance. The suite uses temporary databases, isolated channels, fake AI responses and a separate real Redis test. No provider key is needed.

~~~sh
export TEST_REDIS_URL=redis://127.0.0.1:6379/0
python -m unittest -v
python probe.py http://127.0.0.1:8000
~~~

On PowerShell use `$env:TEST_REDIS_URL = 'redis://127.0.0.1:6379/0'`. Without it the real cluster test skips. Start the app before running probe.py. The probe measures 50 clients across five deliveries each. Use synchronized clocks for a remote host. The GitHub Actions workflow runs tests and a local Compose smoke test without deploying or publishing an image.

## Deployment

### Single container

~~~sh
docker build -t krikbuzz .
docker run --rm -p 127.0.0.1:8000:8000 -v krikdata:/data krikbuzz
~~~

The single container serves [the match](http://127.0.0.1:8000) in local rules mode. For Gemini, inject AI_KEY at runtime using a secret manager or add `--env-file .env` before the image name. Keep secrets out of build arguments and image layers.

### Two application instances plus Redis and Caddy

Use Docker with the Compose v2 plugin. For Gemini, copy .env.example to .env and set AI_KEY and VAPID_SUBJECT privately before starting. Omit the file to run with local rules. Run the probe while the stack is up.

~~~sh
docker compose config --quiet
docker compose up -d --build --wait
python probe.py http://127.0.0.1:8080
docker compose down
~~~

Compose binds the gateway to loopback only. Caddy routes HTTP to the primary and balances WebSocket upgrades across both instances. The named match volume persists data. Redis carries transient messages only. The Docker image runs as UID 10001. Mount a writable local volume at /data. Never run multiple independent simulator processes on the same database.

| Environment | Default | Meaning |
| --- | --- | --- |
| HOST, PORT | 127.0.0.1, 8000 | Docker binds internally to 0.0.0.0 |
| DB | cricket.db | Docker uses /data/cricket.db |
| AI_KEY | unset | Inject on the primary using a host secret manager |
| AI_MODEL, AI_URL | Gemini defaults above | Only use trusted compatible endpoints |
| AI_RPM, AI_RPD, AI_SUMMARIES | 5, 100, 30 | Attempts per minute, rolling day and daily summary subset |
| VAPID_SUBJECT | mailto:admin@example.org | Replace with an operator contact before deployment |
| REDIS_URL, REDIS_CHANNEL | unset, krikbuzz:demo | Shared private Redis service and isolated channel |
| WS_REPLICA | 0 | Set to 1 on the secondary process only |

### Verify a hosted deployment

After configuring HTTPS and WebSocket forwarding, replace the example hostname below with your own. The health endpoint should return `{"status":"ok"}`. The probe exits with an error if a delivery is out of order or the measured maximum reaches one second.

~~~sh
curl --fail https://your-host.example/api/health
python probe.py https://your-host.example
~~~

For a reconnect check, open the match, switch the browser offline for at least ten seconds, and restore connectivity. Check that the WebSocket request uses the previous sequence and the feed catches up in order. For diagnostics, use `docker compose logs --tail=100 primary replica gateway`. Back up the match volume before upgrades and avoid removing it during a restart.

### Before going public

- Choose an always-on host with a persistent local disk, TLS termination and WebSocket upgrades. Route HTTPS and WSS to the loopback gateway. Keep Redis private. Configure health checks at /api/health.
- Store secrets in the deployment environment. Compose can interpolate an ignored local .env file. Python does not load that file directly. Never commit keys, database backups, WAL files, push endpoints, VAPID private keys or tokens. Rotate any previously shared keys.
- Set up backups, log retention, disk monitoring, moderation alerts and rate limits for authentication and AI endpoints. Verify the deployed URL with probe.py and a real reconnect. Check push registration again on the final HTTPS origin.
- At 100,000 fans, measure socket memory, descriptors, event-loop fan-out, outbound bandwidth and replay load. HTTP history currently materializes all requested rows. For multi-host scaling, move durable state to a shared transactional database, elect one simulator and use a durable outbox with replayable events. The current same-host topology has no automatic primary failover.
