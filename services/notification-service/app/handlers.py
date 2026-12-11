import uuid

from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.events.envelope import EventEnvelope
from app.models.notification import Notification, ProcessedEvent

MESSAGES = {
    "OrderCreated": "Your order {order_id} has been placed. Total: {total_amount} {currency}.",
    "OrderConfirmed": "Your order {order_id} is confirmed.",
    "OrderShipped": "Your order {order_id} has shipped.",
    "OrderDelivered": "Your order {order_id} was delivered.",
    "OrderCancelled": "Your order {order_id} was cancelled.",
}


class PoisonMessage(Exception):
    """Malformed event that can never succeed. Retrying is pointless."""


async def process_message(factory: async_sessionmaker, raw: bytes) -> str:
    """Returns 'processed' | 'duplicate' | 'ignored'."""
    try:
        event = EventEnvelope.model_validate_json(raw)
        template = MESSAGES.get(event.event_type)
        if template is None:
            return "ignored"
        text = template.format_map(event.payload)
        customer_id = uuid.UUID(event.payload["customer_id"])
        order_id = uuid.UUID(event.payload["order_id"])
    except (ValidationError, KeyError, ValueError) as exc:
        raise PoisonMessage(str(exc)) from exc

    # One transaction: ledger row + side effect commit together or not at all.
    async with factory() as session, session.begin():
        stmt = (
            insert(ProcessedEvent)
            .values(event_id=event.event_id, event_type=event.event_type)
            .on_conflict_do_nothing(index_elements=["event_id"])
            .returning(ProcessedEvent.event_id)
        )
        if (await session.execute(stmt)).scalar_one_or_none() is None:
            return "duplicate"
        session.add(Notification(
            event_id=event.event_id, customer_id=customer_id, order_id=order_id, message=text
        ))
    return "processed"