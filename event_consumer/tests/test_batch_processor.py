import asyncio
import json

from models import Event
from utils import process_batch


class Record:
    """Minimal stand-in for a Kafka ConsumerRecord."""

    def __init__(self, value):
        self.value = value


def _event(i: int) -> dict:
    return {"user_id": f"u{i}", "event_name": "page_view", "metadata": {"i": i}, "timestamp": "2026-01-01T10:00:00+00:00"}


def test_valid_records_are_parsed_and_inserted():
    captured = []

    def fake_insert(rows, get_conn):
        captured.extend(rows)
        return len(rows)

    records = [Record(json.dumps(_event(i)).encode()) for i in range(3)]
    asyncio.run(process_batch(records, get_conn=None, insert_fn=fake_insert))

    assert len(captured) == 3
    event_id, user_id, event_name, metadata, timestamp = captured[0]
    assert (user_id, event_name) == ("u0", "page_view")
    assert json.loads(metadata) == {"i": 0}
    assert timestamp.startswith("2026-01-01T10:00:00")


def test_bad_records_are_skipped_without_failing_the_batch():
    captured = []
    records = [Record(b"not json"), Record(json.dumps({"user_id": "u1"})), Record(json.dumps(_event(1)))]

    asyncio.run(process_batch(records, get_conn=None, insert_fn=lambda rows, _: captured.extend(rows) or len(rows)))

    assert len(captured) == 1


def test_empty_batch_does_not_touch_the_database():
    def must_not_run(rows, get_conn):
        raise AssertionError("insert should not be called")

    asyncio.run(process_batch([], get_conn=None, insert_fn=must_not_run))


def test_event_id_is_deterministic_and_content_sensitive():
    a = Event(**_event(1))
    b = Event(**_event(1))
    c = Event(**{**_event(1), "metadata": {"i": 2}})

    assert a.event_id() == b.event_id()
    assert a.event_id() != c.event_id()
