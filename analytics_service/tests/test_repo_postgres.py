"""Runs EventsRepo against a real Postgres. Skipped when no database is reachable.

Run locally with: POSTGRES_HOST=localhost pytest
"""

import os
from datetime import datetime, timedelta, timezone

import pytest

psycopg2 = pytest.importorskip("psycopg2")


def _connect():
    return psycopg2.connect(
        host=os.environ["POSTGRES_HOST"], port=os.getenv("POSTGRES_PORT", "5432"), user=os.getenv("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD", "postgres"), dbname=os.getenv("POSTGRES_DB", "events_db"),
    )


def _db_available() -> bool:
    if not os.getenv("POSTGRES_HOST"):
        return False
    try:
        _connect().close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_available(), reason="Postgres not reachable (set POSTGRES_HOST)")


@pytest.fixture
def conn():
    connection = _connect()
    now = datetime.now(timezone.utc)
    with connection.cursor() as cur:
        cur.execute(
            """CREATE TEMP TABLE events (
                   event_id TEXT PRIMARY KEY, user_id TEXT, event_name TEXT,
                   metadata JSONB, timestamp TIMESTAMPTZ)"""
        )
        rows = [
            ("e1", "u1", "page_view", "{}", now - timedelta(minutes=5)),
            ("e2", "u1", "purchase", '{"total": 30}', now - timedelta(minutes=1)),
            ("e3", "u2", "page_view", "{}", now - timedelta(hours=30)),
        ]
        cur.executemany("INSERT INTO events VALUES (%s, %s, %s, %s, %s)", rows)
    yield connection
    connection.close()


def test_repo_queries(conn):
    from repo.events import EventsRepo

    repo = EventsRepo(conn)
    now = datetime.now(timezone.utc)

    assert repo.get_event_count((now - timedelta(hours=1)).isoformat(), now.isoformat()) == 2
    assert repo.get_top_events(1) == [{"event_name": "page_view", "count": 2}]
    assert repo.get_active_users(24) == 1
    events = repo.get_user_events("u1", limit=1)
    assert events[0]["event_name"] == "purchase"
    assert events[0]["metadata"] == {"total": 30}
