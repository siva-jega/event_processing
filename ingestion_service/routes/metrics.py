from fastapi import APIRouter, Response
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST

from services import kafka_service

router = APIRouter()


@router.get("/health")
def health():
    """Health check endpoint."""
    return {"status": "healthy", "kafka_ready": kafka_service.is_ready()}


@router.get("/metrics")
def metrics():
    """Expose Prometheus metrics."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
