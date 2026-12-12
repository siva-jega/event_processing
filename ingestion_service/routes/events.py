import hashlib
import json
import logging

from fastapi import APIRouter, HTTPException, status
from prometheus_client import Counter

from dto import Event, EventResponse
from services import kafka_service

router = APIRouter()
logger = logging.getLogger("ingestion")
events_ingested = Counter("events_ingested_total", "Events acknowledged by Kafka")


@router.post("/events", status_code=status.HTTP_202_ACCEPTED, response_model=EventResponse)
async def post_event(event: Event):
    """Accept an event only after Kafka acknowledges it."""
    payload = event.model_dump()
    payload["timestamp"] = event.timestamp.isoformat()
    # Preserve the existing consumer's key, including metadata, across redelivery.
    key = f"{event.user_id}|{event.event_name}|{payload['timestamp']}|{json.dumps(event.metadata, sort_keys=True)}"
    digest = hashlib.sha256(key.encode()).hexdigest()
    try:
        await kafka_service.send_event_to_kafka(payload)
    except Exception as exc:
        logger.exception("Kafka publish failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Event delivery could not be confirmed. Retry with the same payload.",
        ) from exc

    events_ingested.inc()
    return EventResponse(status="accepted", event_id=digest)
