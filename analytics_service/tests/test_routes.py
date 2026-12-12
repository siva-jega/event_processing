import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from routes import analytics_router, metrics_router
from services import get_events_repo


class FakeRepo:
    def __init__(self):
        self.calls = []

    def get_event_count(self, from_ts, to_ts):
        self.calls.append(("count", from_ts, to_ts))
        return 42

    def get_top_events(self, limit=5):
        return [{"event_name": "page_view", "count": 10}][:limit]

    def get_active_users(self, hours=24):
        self.calls.append(("active", hours))
        return 7

    def get_user_events(self, user_id, limit=10):
        return [{"event_name": "purchase", "metadata": {}, "timestamp": "2026-01-01T10:00:00+00:00"}]


@pytest.fixture
def repo():
    return FakeRepo()


@pytest.fixture
def client(repo):
    app = FastAPI()
    app.include_router(analytics_router, prefix="/analytics")
    app.include_router(metrics_router)
    app.dependency_overrides[get_events_repo] = lambda: repo
    return TestClient(app)


def test_event_count_treats_naive_timestamps_as_utc(client, repo):
    response = client.get("/analytics/events/count", params={"from_ts": "2026-01-01T00:00:00", "to_ts": "2026-01-02T00:00:00"})

    assert response.json() == {"count": 42}
    assert repo.calls[0] == ("count", "2026-01-01T00:00:00+00:00", "2026-01-02T00:00:00+00:00")


def test_event_count_rejects_bad_input(client):
    assert client.get("/analytics/events/count", params={"from_ts": "yesterday", "to_ts": "today"}).status_code == 422
    reversed_range = {"from_ts": "2026-01-02T00:00:00Z", "to_ts": "2026-01-01T00:00:00Z"}
    assert client.get("/analytics/events/count", params=reversed_range).status_code == 400


def test_top_events(client):
    assert client.get("/analytics/top-events", params={"limit": 1}).json() == {
        "top_events": [{"event_name": "page_view", "count": 10}]
    }


@pytest.mark.parametrize(("window", "hours"), [("24h", 24), ("90m", 2), ("7d", 24)])
def test_active_users_window_parsing(client, repo, window, hours):
    response = client.get("/analytics/users/active", params={"window": window})

    assert response.json() == {"active_users": 7, "window": window}
    assert repo.calls[-1] == ("active", hours)


def test_active_users_rejects_malformed_window(client):
    assert client.get("/analytics/users/active", params={"window": "abch"}).status_code == 400


def test_user_events(client):
    body = client.get("/analytics/user/u1/events").json()

    assert body["user_id"] == "u1"
    assert body["events"][0]["event_name"] == "purchase"
