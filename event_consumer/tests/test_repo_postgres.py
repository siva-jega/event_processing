"""Integration test against a real Postgres. Skipped when no database is reachable.

Run locally with: POSTGRES_HOST=localhost pytest
CI provides a Postgres service container.
"""

import os

import pytest

psycopg2 = pytest.importorskip("psycopg2")

from config.database.config import ensure_table, get_conn  # noqa: E402
from repo.events import insert_events  # noqa: E402


def _db_available() -> bool:
    if not os.getenv("POSTGRES_HOST"):
        return False
    try:
        with get_conn():
            return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_available(), reason="Postgres not reachable (set POSTGRES_HOST)")


def test_insert_is_idempotent_on_event_id():
    rows = [("it-evt-1", "u1", "signup", "{}", "2026-01-01T10:00:00+00:00")]
    with get_conn() as conn:
        ensure_table(conn)
        with conn.cursor() as cur:
            cur.execute("DELETE FROM events WHERE event_id = 'it-evt-1'")
        conn.commit()

    assert insert_events(rows, get_conn) == 1
    assert insert_events(rows, get_conn) == 0  # duplicate delivery from Kafka

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM events WHERE event_id = 'it-evt-1'")
        assert cur.fetchone()[0] == 1
