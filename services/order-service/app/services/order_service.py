import uuid
from collections.abc import Sequence
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from app.core.exceptions import ConflictError, InvalidTransitionError, NotFoundError
from app.models.order import Order, OrderItem, OrderStatus
from app.repositories.order_repository import OrderRepository
from app.schemas.order import OrderCreate

ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PENDING: {OrderStatus.CONFIRMED, OrderStatus.CANCELLED},
    OrderStatus.CONFIRMED: {OrderStatus.SHIPPED, OrderStatus.CANCELLED},
    OrderStatus.SHIPPED: {OrderStatus.DELIVERED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}


class OrderService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = OrderRepository(session)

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
        return order

    async def get(self, customer_id: uuid.UUID, order_id: uuid.UUID) -> Order:
        order = await self.repo.get_for_customer(order_id, customer_id)
        if order is None:  # also hides other users' orders (404, not 403)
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
            await self.session.commit()  # version_id_col makes this an optimistic-lock UPDATE
        except (StaleDataError, IntegrityError) as exc:
            await self.session.rollback()
            raise ConflictError("order was modified concurrently; please retry") from exc
        return order