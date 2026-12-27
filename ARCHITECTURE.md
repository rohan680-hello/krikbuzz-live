# Krikbuzz Live architecture

The demo is a single simulated T20 with the stable ID `demo`. On one VM, two Python processes share one SQLite file. Redis distributes events. Caddy handles TLS and chooses a WebSocket worker. Only the primary accepts HTTP writes and advances the match.

## Components

~~~mermaid
flowchart LR
  U[Mobile browser] -->|HTTPS / WSS| G[Caddy]
  G -->|HTTP and WebSocket| P[Python primary]
  G -->|WebSocket| R[Python replica]
  P -->|commit| S[(SQLite WAL on persistent volume)]
  P -->|publish after commit| B[(Redis Pub/Sub)]
  B -->|notifications| R
  R -->|read committed rows| S
  P -->|constrained choices and labels| A[Groq or Gemini]
  P -->|encrypted Web Push| N[Browser push service]
  N --> W[Service worker]
  W --> U
~~~

## Data model

Relationships are logical. SQLite enforces primary keys and the unique email index. The application manages references. Each ball holds a JSON scorecard snapshot, including innings, over, legal count, outcome, player totals, target, sequence, timestamp and commentary. Innings numbers continue across loops. There is no separate matches table.

~~~mermaid
erDiagram
  USERS ||--o{ SESSIONS : authenticates
  USERS ||--o{ PICKS : predicts
  USERS ||--o{ CHAT : sends
  USERS ||--o{ SUBSCRIPTIONS : registers
  USERS {
    int id PK
    string email UK
    string name
    bytes salt
    bytes pw
    string role
  }
  SESSIONS {
    string hash PK
    int uid
    int expires
  }
  PICKS {
    int uid PK
    int innings PK
    int over PK
    string bucket
    int points
  }
  CHAT {
    int id PK
    int uid
    string text
    float ts
  }
  BALLS {
    int seq PK
    json data
  }
  SUMMARIES {
    int innings PK
    json data
  }
  SUBSCRIPTIONS {
    string endpoint PK
    int uid
    json data
  }
~~~

Additional tables store the VAPID signing key, the rolling provider request ledger and retry cooldown. Only the interactive AI launcher creates a verification table. Treat the entire database and backups as sensitive.

## Delivery lifecycle and recovery

1. Every 2.5 seconds the simulator calculates a new snapshot. An SQLite transaction inserts the delivery and settles eligible picks. Wides and no-balls add extras without increasing the legal count.
2. After commit the primary emits to local queues and publishes to Redis. The replica reads new committed rows in sequence when notified and polls every 400 ms while subscribed. Ball history survives Redis restarts. Chat and rankings refresh over HTTP on reconnect.
3. On a WebSocket handshake the hub captures a high-water mark and registers a bounded queue before yielding. A single writer replays batches of 128 rows above the cursor through that boundary, then drains queued messages. Replica notifications at or below the boundary are discarded.
4. A sequence gap or a dropped connection triggers a reconnect from the browser's last saved sequence. Only ball messages advance this cursor. The browser retains the last 16 deliveries for offline viewing.
5. The Azure primary caches nine validated Groq captions and inserts the actual batter for each outcome. The local Gemini option caches style choices. Provider timeouts never hold up a delivery. The server computes every numerical answer and recap fact. See [AI usage](AI_USAGE.md).

## Trade-offs and operational boundaries

- Caddy handles HTTPS and secure WebSocket upgrades. Both workers mount the same persistent Docker volume. Redis stays on the private Compose network. Containers restart unless manually stopped.
- Batching commentary reduces quota use and keeps delivery independent of provider latency. Wording can repeat. Once the request budget is exhausted, the server uses local facts for recaps and rejects chat that it cannot verify.

- A single host and disk are failure domains. Redis adds fan-out capacity, without automatic primary election or cross-host database replication.
- At 100,000 fans, watch descriptors, connection memory, network egress, queue saturation, event-loop delay and reconnect bursts. The HTTP history endpoint currently materializes all requested rows. Use recent cursors. For a larger deployment, stream history, partition hubs, move to a shared transactional database and use a durable outbox with recoverable offsets.
- Monitor sequence progression as well as HTTP health. A health response alone does not prove that the simulator is advancing. Keep private off-host backups of SQLite and check disk usage during the competition.
