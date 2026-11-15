import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.order import Order


class OrderRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, order: Order) -> Order:
        self.session.add(order)
        await self.session.flush()
        return order

    async def get(self, order_id: uuid.UUID) -> Order | None:
        return await self.session.get(Order, order_id)

    async def list(self, limit: int, offset: int) -> Sequence[Order]:
        stmt = select(Order).order_by(Order.created_at.desc()).limit(limit).offset(offset)
        return (await self.session.scalars(stmt)).all()