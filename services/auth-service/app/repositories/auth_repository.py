import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth import User


class AuthRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def add(self, obj: object) -> None:
        self.session.add(obj)

    async def get_user(self, user_id: uuid.UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def get_user_by_email(self, email: str) -> User | None:
        return await self.session.scalar(select(User).where(User.email == email))

    async def get_by_verification_token(self, token_hash: str) -> User | None:
        return await self.session.scalar(
            select(User).where(User.email_verification_token == token_hash)
        )

    async def get_by_reset_token(self, token_hash: str) -> User | None:
        return await self.session.scalar(
            select(User).where(User.password_reset_token == token_hash)
        )