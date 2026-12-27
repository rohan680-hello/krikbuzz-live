# Local verification report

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

No remote repository, public deployment or hosted load test was created during this verification.
