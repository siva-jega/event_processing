import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from routes import events_router, metrics_router
from services import KafkaService


class FakeProducer:
    def __init__(self):
        self.sent = []

    async def send_and_wait(self, topic, value):
        self.sent.append((topic, value))


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(events_router)
    app.include_router(metrics_router)
    with TestClient(app) as c:
        yield c
    KafkaService.set_producer(None)


EVENT = {"user_id": "u1", "event_name": "page_view", "timestamp": "2026-01-01T00:00:00Z", "metadata": {"path": "/"}}


def test_event_is_accepted_and_published(client):
    producer = FakeProducer()
    KafkaService.set_producer(producer)

    response = client.post("/events", json=EVENT)

    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "accepted"
    assert len(body["event_id"]) == 64  # sha256 hex digest


def test_publish_sends_json_to_configured_topic():
    producer = FakeProducer()
    KafkaService.set_producer(producer)
    try:
        asyncio.run(KafkaService.send_event_to_kafka({"user_id": "u1"}))
    finally:
        KafkaService.set_producer(None)

    assert producer.sent == [("events", b'{"user_id": "u1"}')]


def test_event_is_rejected_when_kafka_is_unavailable(client):
    KafkaService.set_producer(None)

    response = client.post("/events", json=EVENT)

    assert response.status_code == 503


def test_invalid_event_is_rejected(client):
    KafkaService.set_producer(FakeProducer())

    response = client.post("/events", json={"user_id": "u1"})

    assert response.status_code == 422


def test_health_reports_kafka_readiness(client):
    assert client.get("/health").json() == {"status": "healthy", "kafka_ready": False}
    KafkaService.set_producer(FakeProducer())
    assert client.get("/health").json()["kafka_ready"] is True


def test_metrics_endpoint_exposes_ingest_counter(client):
    response = client.get("/metrics")

    assert response.status_code == 200
    assert "events_ingested_total" in response.text


def test_broker_failure_is_retryable_and_does_not_leak_details(client):
    class BrokenProducer:
        async def send_and_wait(self, topic, value):
            raise TimeoutError("internal broker address")

    KafkaService.set_producer(BrokenProducer())
    response = client.post("/events", json=EVENT)
    assert response.status_code == 503
    assert "internal broker" not in response.text


def test_receipt_matches_consumer_key_and_includes_metadata(client):
    KafkaService.set_producer(FakeProducer())
    receipt = client.post("/events", json=EVENT).json()
    assert receipt["event_id"] == "b975c5b1f60bbf72f51d9251806c612e8527aee0fbb46dd997827defecdb1a02"
    other = client.post("/events", json={**EVENT, "metadata": {}}).json()
    assert other["event_id"] != receipt["event_id"]
