# Kafka to PostgreSQL

The consumer polls up to `BATCH_SIZE` records with a timeout of `BATCH_TIMEOUT` seconds. It validates the JSON and writes valid events in a transaction. The event ID includes the user, event name, timestamp and sorted metadata. Replaying an event leaves one row.

| Outcome | What happens to the offsets |
| --- | --- |
| Database commit succeeds | Commit the next processed offset in each partition. |
| Database write fails | Wait one second, retry, then wait two seconds before the final attempt. |
| All three attempts fail | Forward the original keys and payloads to `<KAFKA_TOPIC>-dlq`. Commit only once Kafka acknowledges every send. |
| Dead-letter send or offset commit fails | Stop the loop and let Compose restart the consumer. Records can be replayed. |
| Invalid event | Log and skip it. The batch advances once its valid records have been handled. |

A crash between writing and committing offsets can cause duplicate deliveries. PostgreSQL enforces uniqueness on `event_id`. Downstream dead-letter handlers should account for repeated messages.

Configure `KAFKA_SERVER`, `KAFKA_TOPIC`, `KAFKA_GROUP`, `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER` and `POSTGRES_PASSWORD` through the environment. The metrics server on port 8003 exposes `consumer_records_read_total` and `events_processed_total` for records read and rows newly inserted.

See the [stack setup](../README.md), [failure tests](tests/test_delivery.py) and [database integration test](tests/test_repo_postgres.py).
