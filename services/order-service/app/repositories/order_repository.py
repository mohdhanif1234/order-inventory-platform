import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.order import Order, OrderStatus


class OrderRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, order: Order) -> Order:
        self.session.add(order)
        await self.session.flush()
        return order

    async def get_for_customer(self, order_id: uuid.UUID, customer_id: uuid.UUID) -> Order | None:
        return await self.session.scalar(
            select(Order).where(Order.id == order_id, Order.customer_id == customer_id)
        )

    async def list_for_customer(
        self, customer_id: uuid.UUID, status: OrderStatus | None, limit: int, offset: int
    ) -> tuple[Sequence[Order], int]:
        conds = [Order.customer_id == customer_id]
        if status:
            conds.append(Order.status == status)
        total = await self.session.scalar(select(func.count()).select_from(Order).where(*conds))
        rows = await self.session.scalars(
            select(Order).where(*conds).order_by(Order.created_at.desc()).limit(limit).offset(offset)
        )
        return rows.all(), total or 0