# import uuid
# from collections.abc import Sequence
# from decimal import Decimal

# from sqlalchemy.exc import IntegrityError
# from sqlalchemy.ext.asyncio import AsyncSession
# from sqlalchemy.orm.exc import StaleDataError

# from app.core.exceptions import ConflictError, InvalidTransitionError, NotFoundError
# from app.models.order import Order, OrderItem, OrderStatus
# from app.repositories.order_repository import OrderRepository
# from app.schemas.order import OrderCreate

# ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
#     OrderStatus.PENDING: {OrderStatus.CONFIRMED, OrderStatus.CANCELLED},
#     OrderStatus.CONFIRMED: {OrderStatus.SHIPPED, OrderStatus.CANCELLED},
#     OrderStatus.SHIPPED: {OrderStatus.DELIVERED},
#     OrderStatus.DELIVERED: set(),
#     OrderStatus.CANCELLED: set(),
# }


# class OrderService:
#     def __init__(self, session: AsyncSession) -> None:
#         self.session = session
#         self.repo = OrderRepository(session)

#     async def create(self, customer_id: uuid.UUID, data: OrderCreate) -> Order:
#         total = sum((i.unit_price * i.quantity for i in data.items), Decimal("0"))
#         order = Order(
#             customer_id=customer_id,
#             currency=data.currency,
#             total_amount=total,
#             items=[OrderItem(**i.model_dump()) for i in data.items],
#         )
#         await self.repo.add(order)
#         await self.session.commit()
#         return order

#     async def get(self, customer_id: uuid.UUID, order_id: uuid.UUID) -> Order:
#         order = await self.repo.get_for_customer(order_id, customer_id)
#         if order is None:  # also hides other users' orders (404, not 403)
#             raise NotFoundError(f"order {order_id} not found")
#         return order

#     async def list(
#         self, customer_id: uuid.UUID, status: OrderStatus | None, limit: int, offset: int
#     ) -> tuple[Sequence[Order], int]:
#         return await self.repo.list_for_customer(customer_id, status, limit, offset)

#     async def cancel(self, customer_id: uuid.UUID, order_id: uuid.UUID) -> Order:
#         order = await self.get(customer_id, order_id)
#         return await self._transition(order, OrderStatus.CANCELLED)

#     async def _transition(self, order: Order, new: OrderStatus) -> Order:
#         """Single place that enforces the state machine. Saga/consumers will reuse it."""
#         if new not in ALLOWED_TRANSITIONS[order.status]:
#             raise InvalidTransitionError(f"cannot move order from {order.status} to {new}")
#         order.status = new
#         try:
#             await self.session.commit()  # version_id_col makes this an optimistic-lock UPDATE
#         except (StaleDataError, IntegrityError) as exc:
#             await self.session.rollback()
#             raise ConflictError("order was modified concurrently; please retry") from exc
#         return order

import asyncio
import logging
import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from app.core.exceptions import ConflictError, InvalidTransitionError, NotFoundError
from app.events.envelope import EventEnvelope
from app.events.publisher import EventPublisher, NoopPublisher
from app.events.topics import ORDER_EVENTS
from app.models.order import Order, OrderItem, OrderStatus
from app.repositories.order_repository import OrderRepository
from app.schemas.order import OrderCreate

logger = logging.getLogger(__name__)

ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PENDING: {OrderStatus.CONFIRMED, OrderStatus.CANCELLED},
    OrderStatus.CONFIRMED: {OrderStatus.SHIPPED, OrderStatus.CANCELLED},
    OrderStatus.SHIPPED: {OrderStatus.DELIVERED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}

STATUS_EVENTS: dict[OrderStatus, str] = {
    OrderStatus.CONFIRMED: "OrderConfirmed",
    OrderStatus.SHIPPED: "OrderShipped",
    OrderStatus.DELIVERED: "OrderDelivered",
    OrderStatus.CANCELLED: "OrderCancelled",
}
PUBLISH_TIMEOUT_SECONDS = 10


def _payload(order: Order) -> dict[str, Any]:
    return {
        "order_id": str(order.id),
        "customer_id": str(order.customer_id),
        "status": order.status.value,
        "total_amount": str(order.total_amount),  # money as string, never float
        "currency": order.currency,
        "version": order.version,
        "items": [
            {"product_id": str(i.product_id), "quantity": i.quantity, "unit_price": str(i.unit_price)}
            for i in order.items
        ],
    }


class OrderService:
    def __init__(self, session: AsyncSession, publisher: EventPublisher | None = None) -> None:
        self.session = session
        self.repo = OrderRepository(session)
        self.publisher = publisher or NoopPublisher()

    async def _emit(self, event_type: str, order: Order) -> None:
        """Publish AFTER commit. A failure is logged, never raised: the order already exists.
        This is the dual-write gap that the Week 5 outbox closes."""
        event = EventEnvelope(
            event_type=event_type, source="order-service",
            aggregate_id=str(order.id), payload=_payload(order),
        )
        try:
            await asyncio.wait_for(
                self.publisher.publish(ORDER_EVENTS, event), timeout=PUBLISH_TIMEOUT_SECONDS
            )
        except Exception:
            logger.exception("failed to publish %s for order %s", event_type, order.id)

    async def create(self, customer_id: uuid.UUID, data: OrderCreate) -> Order:
        total = sum((i.unit_price * i.quantity for i in data.items), Decimal("0"))
        order = Order(
            customer_id=customer_id,
            currency=data.currency,
            total_amount=total,
            items=[OrderItem(**i.model_dump()) for i in data.items],
        )
        await self.repo.add(order)
        await self.session.commit()
        await self._emit("OrderCreated", order)
        return order

    async def get(self, customer_id: uuid.UUID, order_id: uuid.UUID) -> Order:
        order = await self.repo.get_for_customer(order_id, customer_id)
        if order is None:
            raise NotFoundError(f"order {order_id} not found")
        return order

    async def list(
        self, customer_id: uuid.UUID, status: OrderStatus | None, limit: int, offset: int
    ) -> tuple[Sequence[Order], int]:
        return await self.repo.list_for_customer(customer_id, status, limit, offset)

    async def cancel(self, customer_id: uuid.UUID, order_id: uuid.UUID) -> Order:
        order = await self.get(customer_id, order_id)
        return await self._transition(order, OrderStatus.CANCELLED)

    async def _transition(self, order: Order, new: OrderStatus) -> Order:
        """Single place that enforces the state machine. Saga/consumers will reuse it."""
        if new not in ALLOWED_TRANSITIONS[order.status]:
            raise InvalidTransitionError(f"cannot move order from {order.status} to {new}")
        order.status = new
        try:
            await self.session.commit()
        except (StaleDataError, IntegrityError) as exc:
            await self.session.rollback()
            raise ConflictError("order was modified concurrently; please retry") from exc
        await self._emit(STATUS_EVENTS[new], order)
        return order

    async def advance(self, customer_id: uuid.UUID, order_id: uuid.UUID, new: OrderStatus) -> Order:
        """Dev-only entry point to drive the state machine by hand."""
        order = await self.get(customer_id, order_id)
        return await self._transition(order, new)