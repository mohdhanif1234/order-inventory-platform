import uuid
from typing import Annotated

from fastapi import Cookie, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import UnauthorizedError
from app.core.security import decode_jwt
from app.db.session import get_session
from app.models.auth import User
from app.services.auth_service import AuthService

Session = Annotated[AsyncSession, Depends(get_session)]


def get_auth_service(session: Session) -> AuthService:
    return AuthService(session)


Svc = Annotated[AuthService, Depends(get_auth_service)]


async def get_current_user(
    session: Session, access_token: Annotated[str | None, Cookie()] = None
) -> User:
    if not access_token:
        raise UnauthorizedError("Not authenticated.")
    payload = decode_jwt(access_token, "access")
    user = await session.get(User, uuid.UUID(payload["sub"]))
    if user is None or not user.is_active:
        raise UnauthorizedError("Not authenticated.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]