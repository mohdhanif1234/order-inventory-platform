import uuid
from collections.abc import Sequence
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from app.core.exceptions import ConflictError, InvalidTransitionError, NotFoundError
from app.models.order import Order, OrderItem, OrderStatus
from app.repositories.order_repository import OrderRepository
from app.schemas.order import OrderCreate, OrderStatusUpdate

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

    async def create(self, data: OrderCreate) -> Order:
        total = sum((i.unit_price * i.quantity for i in data.items), Decimal("0"))
        order = Order(
            customer_id=data.customer_id,
            currency=data.currency,
            total_amount=total,
            items=[OrderItem(**i.model_dump()) for i in data.items],
        )
        await self.repo.add(order)
        await self.session.commit()
        return order

    async def get(self, order_id: uuid.UUID) -> Order:
        order = await self.repo.get(order_id)
        if order is None:
            raise NotFoundError(f"order {order_id} not found")
        return order

    async def list(self, limit: int, offset: int) -> Sequence[Order]:
        return await self.repo.list(limit, offset)

    async def update_status(self, order_id: uuid.UUID, data: OrderStatusUpdate) -> Order:
        order = await self.get(order_id)
        if order.version != data.expected_version:
            raise ConflictError("order was modified by someone else; refetch and retry")
        if data.status not in ALLOWED_TRANSITIONS[order.status]:
            raise InvalidTransitionError(f"cannot move {order.status} -> {data.status}")
        order.status = data.status
        try:
            await self.session.commit()
        except (StaleDataError, IntegrityError) as exc:
            await self.session.rollback()
            raise ConflictError("concurrent update detected; retry") from exc
        return order