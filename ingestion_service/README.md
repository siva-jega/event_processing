# Event ingestion

`POST /events` validates the request and awaits a Kafka acknowledgement before returning HTTP 202. A missing producer or failed acknowledgement returns 503. Retry the same event with its original timestamp and metadata. The consumer uses the same ID to deduplicate retries.

```bash
curl -X POST http://localhost:8004/events -H 'Content-Type: application/json' \
  -d '{"user_id":"u1","event_name":"page_view","timestamp":"2026-01-01T00:00:00Z","metadata":{"path":"/"}}'
```

The response contains `status` and `event_id`. A receipt confirms publication to Kafka. Analytics can lag until the consumer commits to PostgreSQL.

- `GET /health` reports whether the app has a producer. A broker can still fail during a publish.
- `GET /metrics` includes `events_ingested_total`, the count of acknowledged events.
- `KAFKA_SERVER` and `KAFKA_TOPIC` select the broker and topic. The Compose defaults are `kafka:9092` and `events`.
- `OTEL_EXPORTER_OTLP_ENDPOINT` selects the trace collector.

See the [stack setup](../README.md) and [request and failure tests](tests/test_events.py).
