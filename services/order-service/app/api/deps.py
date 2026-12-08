import uuid
from typing import Annotated

from fastapi import Cookie, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import UnauthorizedError
from app.core.security import decode_access_token
from app.db.session import get_session
from app.services.order_service import OrderService


async def get_current_user_id(
    access_token: Annotated[str | None, Cookie()] = None,
    authorization: Annotated[str | None, Header()] = None,
) -> uuid.UUID:
    token = access_token
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:]
    if not token:
        raise UnauthorizedError("Not authenticated.")
    payload = decode_access_token(token)
    try:
        return uuid.UUID(payload["sub"])
    except ValueError as exc:
        raise UnauthorizedError("Invalid token subject.") from exc


def get_order_service(session: Annotated[AsyncSession, Depends(get_session)]) -> OrderService:
    return OrderService(session)


UserId = Annotated[uuid.UUID, Depends(get_current_user_id)]
Svc = Annotated[OrderService, Depends(get_order_service)]