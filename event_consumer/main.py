import asyncio
import logging

from prometheus_client import Counter, start_http_server

from config.config import (
    create_consumer,
    create_dlq_producer,
    ensure_table,
    get_conn,
    get_settings,
    init_tracer,
)
from utils.delivery import deliver

logger = logging.getLogger("consumer")
records_read = Counter("consumer_records_read_total", "Records returned by Kafka, including redeliveries")


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = get_settings()
    init_tracer(settings, service_name="event-consumer")
    start_http_server(settings.METRICS_PORT)
    with get_conn() as conn:
        ensure_table(conn)

    consumer = create_consumer(settings)
    try:
        producer = create_dlq_producer(settings)
        try:
            while True:
                # Process one bounded poll completely before advancing any offsets.
                partitions = consumer.poll(
                    timeout_ms=max(1, int(settings.BATCH_TIMEOUT * 1000)),
                    max_records=settings.BATCH_SIZE,
                )
                batch = [message for messages in partitions.values() for message in messages]
                if batch:
                    records_read.inc(len(batch))
                    await deliver(batch, get_conn, consumer, producer, settings.KAFKA_TOPIC + "-dlq")
        finally:
            producer.close(timeout=15)
    finally:
        consumer.close(autocommit=False)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("shutting down consumer")
