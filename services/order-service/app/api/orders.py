import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import Svc, UserId
from app.models.order import OrderStatus
from app.schemas.order import OrderCreate, OrderListResponse, OrderRead

router = APIRouter(prefix="/api/v1/orders", tags=["orders"])


@router.post("", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
async def create_order(body: OrderCreate, user_id: UserId, svc: Svc):
    return await svc.create(user_id, body)


@router.get("", response_model=OrderListResponse)
async def list_orders(
    user_id: UserId,
    svc: Svc,
    status_filter: Annotated[OrderStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    items, total = await svc.list(user_id, status_filter, limit, offset)
    return OrderListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{order_id}", response_model=OrderRead)
async def get_order(order_id: uuid.UUID, user_id: UserId, svc: Svc):
    return await svc.get(user_id, order_id)

@router.post("/{order_id}/cancel", response_model=OrderRead)
async def cancel_order(order_id: uuid.UUID, user_id: UserId, svc: Svc):
    return await svc.cancel(user_id, order_id)

@router.post("/{order_id}/confirm", response_model=OrderRead)
async def confirm(order_id: uuid.UUID, user_id: UserId, svc: Svc):
    return await svc.advance(user_id, order_id, OrderStatus.CONFIRMED)

@router.post("/{order_id}/ship", response_model=OrderRead)
async def ship(order_id: uuid.UUID, user_id: UserId, svc: Svc):
    return await svc.advance(user_id, order_id, OrderStatus.SHIPPED)

@router.post("/{order_id}/deliver", response_model=OrderRead)
async def deliver(order_id: uuid.UUID, user_id: UserId, svc: Svc):
    return await svc.advance(user_id, order_id, OrderStatus.DELIVERED)