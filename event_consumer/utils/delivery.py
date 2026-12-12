"""Commit only offsets covered by a database write or acknowledged dead-letter delivery."""

import asyncio
import logging

from kafka.structs import OffsetAndMetadata, TopicPartition

from .batch_processor import process_batch

logger = logging.getLogger("consumer")


async def deliver(batch, get_conn, consumer, producer, dlq_topic):
    """Let DLQ or offset errors stop the consumer so Kafka can replay the batch."""
    if not batch:
        return

    for attempt in range(3):
        try:
            await process_batch(batch, get_conn)
            break
        except Exception:
            if attempt < 2:
                logger.warning("Batch failed. Retrying in %ss", 2 ** attempt)
                await asyncio.sleep(2 ** attempt)
            else:
                logger.exception("All three attempts failed. Forwarding to %s", dlq_topic)
                # Preserve wire bytes and keys. A queued send is not a broker acknowledgement.
                futures = [producer.send(dlq_topic, value=r.value, key=r.key) for r in batch]
                for future in futures:
                    future.get(timeout=15)

    offsets = {}
    for record in batch:
        tp = TopicPartition(record.topic, record.partition)
        offsets[tp] = max(offsets.get(tp, 0), record.offset + 1)
    consumer.commit(offsets={tp: OffsetAndMetadata(offset, "", -1) for tp, offset in offsets.items()})
