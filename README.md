# Event Processing Platform

[![ci](https://github.com/siva-jega/event_processing/actions/workflows/ci.yml/badge.svg)](https://github.com/siva-jega/event_processing/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11-blue)
![Kafka](https://img.shields.io/badge/Kafka-event%20streaming-231F20)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

A small, production-style **event analytics pipeline**: an HTTP ingestion API publishes events to Kafka, a batching consumer writes them to Postgres idempotently, and an analytics API serves cached aggregates that also feed Superset dashboards. Every service exports Prometheus metrics and OpenTelemetry traces.

![Superset dashboard built on the events table](docs/charts.jpeg)

## Architecture

```mermaid
flowchart LR
    C[Clients / load test] -->|POST /events| I[Ingestion API<br/>FastAPI + aiokafka]
    I -->|topic: events| K[(Kafka)]
    K --> W[Event consumer<br/>batching + retries]
    W -->|idempotent upsert| P[(Postgres<br/>events)]
    W -.->|after 3 failed attempts| D[(topic: events-dlq)]
    P --> A[Analytics API<br/>FastAPI]
    A <--> R[(Redis cache)]
    P --> S[Superset dashboards]
    I & W & A -.-> O[OTel collector / Prometheus]
```

| Service | Port (host) | Responsibility |
|---|---|---|
| `ingestion_service` | `8004` API and metrics | Returns a receipt after Kafka acknowledges the event. Its ID matches the database key. Returns **503** when delivery cannot be confirmed. |
| `event_consumer` | `8003` metrics | Polls up to 500 records with a 0.5 s timeout. Retries failed writes and waits for dead-letter acknowledgements. |
| `analytics_service` | `8002` API | Count, top events, active users and per-user history, with Redis caching (30â€“60 s). |
| Superset | `8088` | Dashboards on the `events` table |

### Design decisions

- **Idempotent writes.** `event_id` is a SHA-256 of user, event, timestamp and metadata, and inserts use `ON CONFLICT DO NOTHING`. Kafka's at-least-once redelivery can't create duplicate rows (covered by an integration test).
- **Batching.** Records are parsed concurrently and written with a single `execute_values` call per batch, off the event loop (`asyncio.to_thread`).
- **Failure isolation.** Bad records are skipped and logged without failing the batch. Batches that fail three times go to `events-dlq`. The consumer commits the next offset per partition only after a successful write or confirmed dead-letter delivery. If either the dead-letter send or the offset commit fails, the consumer exits and Compose restarts it.
- **Timezone-safe analytics.** All queries use timezone-aware timestamps. Timestamps without an offset in the API are treated as UTC.

## Quick start (Docker)

Requires Docker with Compose v2.

```bash
docker compose -f docker/docker-compose.yml up --build
```

Wait until `ingestion`, `consumer` and `analytics` log that they're running (each one waits for Kafka/Postgres first). The `events_db` database and `events` table are created automatically.

From a second terminal at the repository root, send events and query them.

```bash
pip install aiohttp
python tools/send_events.py                       # 300 synthetic events across 30 users

curl "http://localhost:8002/analytics/top-events?limit=5"
curl "http://localhost:8002/analytics/users/active?window=24h"
curl "http://localhost:8002/analytics/events/count?from_ts=2026-01-01T00:00:00Z&to_ts=2030-01-01T00:00:00Z"
```

### Dashboards (optional)

```bash
docker exec -it superset superset db upgrade
docker exec -it superset superset fab create-admin --username admin --firstname Admin \
  --lastname User --email admin@example.com --password admin
docker exec -it superset superset init
```

Open <http://localhost:8088>, log in, and add a database with the URI `postgresql://postgres:postgres@postgres:5432/events_db`. Then build charts on the `events` table. A Postman collection is in [`postman/`](postman/).

## API

**Ingestion** (`http://localhost:8004`)

| Method | Path | Notes |
|---|---|---|
| POST | `/events` | `{"user_id": "u1", "event_name": "page_view", "timestamp": "2026-01-01T10:00:00Z", "metadata": {}}` â†’ `202 {"status": "accepted", "event_id": "<sha256>"}`; `503` if Kafka is down; `422` on invalid payload |
| GET | `/health` | `{"status": "healthy", "kafka_ready": true}` |
| GET | `/metrics` | Prometheus |

**Analytics** (`http://localhost:8002`)

| Method | Path | Notes |
|---|---|---|
| GET | `/analytics/events/count?from_ts=&to_ts=` | ISO-8601 timestamps. Values without an offset are UTC. |
| GET | `/analytics/top-events?limit=5` | Cached 30 s |
| GET | `/analytics/users/active?window=24h` | `24h` or `90m` style windows, cached 60 s |
| GET | `/analytics/user/{user_id}/events?limit=10` | Most recent first |
| GET | `/metrics` | Prometheus |

## Load testing

```bash
pip install aiohttp
python load_test.py        # 250 requests/s for 30 s against the ingestion API; prints success rate and p95 latency
```

## Tests

Each service has its own test suite. Install [uv](https://github.com/astral-sh/uv) for the commands below. The Postgres integration tests run when `POSTGRES_HOST` is set (CI starts a Postgres container):

```bash
cd ingestion_service       # or event_consumer / analytics_service
uv venv && source .venv/bin/activate
uv pip install -r pyproject.toml pytest httpx
POSTGRES_HOST=localhost python -m pytest -q
```

CI runs `ruff`, validates the compose file and runs all three suites on every push.

## Repository layout

```text
ingestion_service/   FastAPI ingestion API (routes, DTOs, aiokafka producer)
event_consumer/      Kafka consumer, batch processor, Postgres repository, DLQ
analytics_service/   FastAPI analytics API, EventsRepo, Redis cache
docker/              docker-compose stack, OTel collector config, Superset image
tools/send_events.py synthetic event generator
load_test.py         async load test
```

Each service folder has its own README with deeper notes.

## Limitations and next steps

- A crash after a write and before an offset commit can replay a batch. Database inserts are idempotent. Dead-letter consumers should also handle duplicates. Invalid records are logged and skipped.
- No authentication on the APIs yet. It's meant for a private network.
- Prometheus and Grafana aren't part of the compose stack. The services expose `/metrics` for an external scraper.

## License

[MIT](LICENSE)
