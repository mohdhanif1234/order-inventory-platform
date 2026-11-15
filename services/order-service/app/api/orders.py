import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.schemas.order import OrderCreate, OrderRead, OrderStatusUpdate
from app.services.order_service import OrderService

router = APIRouter(prefix="/orders", tags=["orders"])


def get_service(session: Annotated[AsyncSession, Depends(get_session)]) -> OrderService:
    return OrderService(session)


Svc = Annotated[OrderService, Depends(get_service)]


@router.post("", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
async def create_order(body: OrderCreate, svc: Svc):
    return await svc.create(body)


@router.get("/{order_id}", response_model=OrderRead)
async def get_order(order_id: uuid.UUID, svc: Svc):
    return await svc.get(order_id)


@router.get("", response_model=list[OrderRead])
async def list_orders(
    svc: Svc,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return await svc.list(limit, offset)


@router.patch("/{order_id}/status", response_model=OrderRead)
async def update_status(order_id: uuid.UUID, body: OrderStatusUpdate, svc: Svc):
    return await svc.update_status(order_id, body)