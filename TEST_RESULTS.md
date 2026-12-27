# Verification report

## Public Azure checks on 27 December 2026

- The [live match](https://krikbuzz-live-r68demo.indonesiacentral.cloudapp.azure.com/) returned HTTP 200 in an isolated Edge session. Secure WebSocket sequences 2515, 2516 and 2517 arrived consecutively.
- Before the Groq switch, 50 public clients received five ordered deliveries each. Three missed deliveries matched HTTP history and replayed before live delivery. The raw maximum timestamp difference was 3276.98 ms. The client clock was ahead by about 2.83 to 2.93 seconds. Server clock checks over SSH before and after the run gave a conservative adjusted upper bound of 445.08 ms. This is a sample with clock correction, not a guarantee for other networks.
- With Groq enabled, generated captions appeared on balls 2054 and 2132. Model moderation accepted a safe message and blocked abuse with HTTP 422. The top scorer answer at sequence 2059 matched Sam's 42 runs. Innings 18 returned three highlights with the AI flag set.
- The local regression run after the provider update passed 17 tests and skipped the real Redis test because TEST_REDIS_URL was unset. The GitHub workflow supplies Redis.

## Earlier local verification

**27 December 2026 · Windows x64 · Python 3.12 · Redis 8.12.2**

The final run of `python -m unittest -v` passed 15 of 15 tests in 34.195 seconds, including both simulated and real Redis tests. `python -m pip check` found no broken dependencies.

## Real-time delivery

Two independent Python processes shared a temporary SQLite WAL database and a dedicated Pub/Sub channel on a real Redis server. Each accepted 25 concurrent WebSocket clients. The primary accepted a chat message and the replica delivered it. The replica rejected writes.

| Run | Ordered receipts | Median | p95 | Maximum |
| --- | ---: | ---: | ---: | ---: |
| First two-process run | 250/250 | 36.83 ms | 86.73 ms | 89.73 ms |
| Final two-process run | 250/250 | 29.62 ms | 57.45 ms | 61.84 ms |

Latency is measured from the server event timestamp to receipt by a local test client. All observations were below one second. These measurements do not predict public network latency. The separate in-process contract test received 150 deliveries across 50 clients, with a final maximum of 132.58 ms.

The reconnect test disconnected a primary client, waited three deliveries and reconnected it to the replica. All three replayed events matched HTTP history in order. The next live sequence followed without a gap or duplicate. A separate test exercised 260 stored deliveries crossing multiple replay batches and the transition to the next live delivery.

## Product checks

- Auth, role enforcement, session revocation, predictions, cricket scoring, moderation responses, rate limits, push registration endpoints, static assets, API history and leaderboard passed the contract and unit tests.
- A temporary Firefox profile registered a real push subscription. After navigation away from the match, the push service accepted a test wicket and the service worker received it. A test listener reported receipt. This does not establish operating-system display after browser shutdown. Chrome and Edge isolated profiles had previously denied registration or timed out.
- Edge with axe-core reported no automated WCAG A/AA violations in the tested match views at 320, 390, 768 and 1280 pixels. No page overflow was observed. The skip link received first keyboard focus, the dialog passed the automated scan and the score reloaded offline. Manual assistive-technology testing is still recommended.
- The previous Gemini run recorded passing checks for commentary choices, abusive and safe chat, grounded top scorer and three highlights. The final regression suite used controlled model responses. No fresh key or provider requests were needed.
- Git ignore checks covered environment files, local databases and sidecars, private keys and credentials. Compose and workflow YAML parsed successfully. Docker and WSL were unavailable on the test machine, so no local container build or gateway smoke test was performed. The workflow includes those steps for a Docker-enabled runner.

These earlier local measurements are separate from the Azure checks above.
