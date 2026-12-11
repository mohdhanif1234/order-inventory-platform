from typing import Protocol

from aiokafka import AIOKafkaProducer

from app.events.envelope import EventEnvelope


class EventPublisher(Protocol):
    async def publish(self, topic: str, event: EventEnvelope) -> None: ...


class NoopPublisher:
    """Default for tests/scripts: drops events."""

    async def publish(self, topic: str, event: EventEnvelope) -> None:
        return None


class KafkaPublisher:
    def __init__(self, bootstrap_servers: str, client_id: str) -> None:
        self._producer = AIOKafkaProducer(
            bootstrap_servers=bootstrap_servers,
            client_id=client_id,
            acks="all",              # wait for the broker to persist
            enable_idempotence=True, # no duplicates from producer retries
            linger_ms=5,
            request_timeout_ms=10_000,
        )

    async def start(self) -> None:
        await self._producer.start()  # fails fast if the broker is unreachable

    async def stop(self) -> None:
        await self._producer.stop()

    async def publish(self, topic: str, event: EventEnvelope) -> None:
        await self._producer.send_and_wait(
            topic,
            key=event.aggregate_id.encode(),
            value=event.model_dump_json().encode(),
            headers=[("event_type", event.event_type.encode())],
        )