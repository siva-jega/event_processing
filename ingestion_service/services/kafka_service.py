import json
from aiokafka import AIOKafkaProducer

from config.config import get_settings

settings = get_settings()


class KafkaService:
    """Singleton service for Kafka operations."""

    _instance = None
    _producer: AIOKafkaProducer | None = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @classmethod
    def set_producer(cls, prod: AIOKafkaProducer | None):
        """Set the Kafka producer instance."""
        cls._producer = prod

    @classmethod
    def is_ready(cls) -> bool:
        """True once the Kafka producer has been started."""
        return cls._producer is not None

    @classmethod
    async def send_event_to_kafka(cls, payload: dict):
        """Propagate send failures so the request can be retried."""
        if cls._producer is None:
            raise RuntimeError("Kafka producer is not ready")
        await cls._producer.send_and_wait(settings.KAFKA_TOPIC, json.dumps(payload).encode("utf-8"))


kafka_service = KafkaService()
