"""Failure injection at the database, dead-letter broker and offset boundaries."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call

import pytest
from kafka.structs import TopicPartition

from models import Event
from utils import delivery, process_batch


def record(offset=0, partition=0):
    return SimpleNamespace(
        topic="events", partition=partition, offset=offset, key=b"key",
        value=b'{"user_id":"u1","event_name":"page_view","timestamp":"2026-01-01T00:00:00Z","metadata":{"path":"/"}}',
    )


def test_receipt_matches_ingestion_contract():
    assert Event.model_validate_json(record().value).event_id() == "b975c5b1f60bbf72f51d9251806c612e8527aee0fbb46dd997827defecdb1a02"


def test_database_error_escapes_processor():
    with pytest.raises(ConnectionError):
        asyncio.run(process_batch([record()], None, Mock(side_effect=ConnectionError())))


@pytest.fixture
def pipeline(monkeypatch):
    process = AsyncMock()
    sleep = AsyncMock()
    monkeypatch.setattr(delivery, "process_batch", process)
    monkeypatch.setattr(delivery.asyncio, "sleep", sleep)
    return process, sleep, Mock(), Mock()


def test_recovers_then_commits_only_processed_offsets(pipeline):
    process, sleep, consumer, producer = pipeline
    process.side_effect = [ConnectionError(), None]
    batch = [record(4), record(6), record(3, 1)]
    asyncio.run(delivery.deliver(batch, None, consumer, producer, "events-dlq"))
    sleep.assert_awaited_once_with(1)
    producer.send.assert_not_called()
    consumer.commit.assert_called_once()
    offsets = consumer.commit.call_args.kwargs["offsets"]
    assert {tp: value.offset for tp, value in offsets.items()} == {
        TopicPartition("events", 0): 7, TopicPartition("events", 1): 4,
    }


def test_waits_for_dlq_before_commit(pipeline):
    process, sleep, consumer, producer = pipeline
    process.side_effect = ConnectionError()
    producer.send.return_value.get.side_effect = lambda timeout: consumer.commit.assert_not_called()
    batch = [record(), record(1)]
    asyncio.run(delivery.deliver(batch, None, consumer, producer, "events-dlq"))
    assert process.await_count == 3
    assert sleep.await_args_list == [call(1), call(2)]
    assert producer.send.call_args_list == [call("events-dlq", value=r.value, key=r.key) for r in batch]
    assert producer.send.return_value.get.call_count == 2
    consumer.commit.assert_called_once()


@pytest.mark.parametrize("failure", ["send", "ack"])
def test_dlq_failure_leaves_offsets_uncommitted(pipeline, failure):
    process, _, consumer, producer = pipeline
    process.side_effect = ConnectionError()
    if failure == "ack":
        producer.send.return_value.get.side_effect = [None, TimeoutError()]
    else:
        producer.send.side_effect = TimeoutError()
    with pytest.raises(TimeoutError):
        asyncio.run(delivery.deliver([record(), record(1)], None, consumer, producer, "events-dlq"))
    consumer.commit.assert_not_called()


def test_failed_offset_commit_does_not_send_durable_rows_to_dlq(pipeline):
    _, _, consumer, producer = pipeline
    consumer.commit.side_effect = RuntimeError("rebalance")
    with pytest.raises(RuntimeError, match="rebalance"):
        asyncio.run(delivery.deliver([record()], None, consumer, producer, "events-dlq"))
    producer.send.assert_not_called()
