import uuid
from datetime import timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ConflictError, DomainError, ForbiddenError, UnauthorizedError
from app.core.security import (
    DUMMY_HASH, create_jwt, decode_jwt, generate_token, hash_password, hash_token, verify_password,
)
from app.models.auth import User, utcnow
from app.repositories.auth_repository import AuthRepository
from app.schemas.auth import LoginRequest, RegisterRequest, ResetPasswordRequest

INVALID_LINK = "This link is invalid or has expired."


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = AuthRepository(session)
        self.s = get_settings()

    def _issue_tokens(self, user: User) -> tuple[str, str]:
        access = create_jwt(str(user.id), "access", timedelta(minutes=self.s.access_token_minutes))
        refresh = create_jwt(str(user.id), "refresh", timedelta(days=self.s.refresh_token_days))
        return access, refresh

    def _expired(self, user: User, ttl: timedelta) -> bool:
        return user.token_send_at is None or utcnow() - user.token_send_at > ttl

    async def register(self, data: RegisterRequest) -> tuple[User, str]:
        if await self.repo.get_user_by_email(data.email):
            raise ConflictError("This email is already registered.")
        raw, hashed = generate_token()
        user = User(
            first_name=data.first_name, last_name=data.last_name, email=data.email,
            password=await hash_password(data.password),
            email_verification_token=hashed, token_send_at=utcnow(),
        )
        self.repo.add(user)
        try:
            await self.session.commit()
        except IntegrityError as exc:  # two simultaneous signups
            await self.session.rollback()
            raise ConflictError("This email is already registered.") from exc
        return user, raw

    async def verify_email(self, raw: str) -> None:
        user = await self.repo.get_by_verification_token(hash_token(raw))
        if user is None or self._expired(user, timedelta(hours=self.s.verify_token_hours)):
            raise DomainError(INVALID_LINK)
        user.email_verified_at = utcnow()
        user.email_verification_token = None
        user.token_send_at = None
        await self.session.commit()

    async def resend_verification(self, email: str) -> tuple[User, str] | None:
        user = await self.repo.get_user_by_email(email)
        if not user or user.email_verified_at or not user.is_active:
            return None
        raw, user.email_verification_token = generate_token()
        user.token_send_at = utcnow()
        await self.session.commit()
        return user, raw

    async def login(self, data: LoginRequest) -> tuple[User, str, str]:
        user = await self.repo.get_user_by_email(data.email)
        ok = await verify_password(data.password, user.password if user else DUMMY_HASH)
        if user is None or not ok:
            raise UnauthorizedError("Invalid email or password.")
        if user.email_verified_at is None:
            raise ForbiddenError("Please verify your email before logging in.")
        if not user.is_active:
            raise ForbiddenError("Account is inactive.")
        access, refresh = self._issue_tokens(user)
        return user, access, refresh

    async def refresh(self, raw: str) -> tuple[str, str]:
        payload = decode_jwt(raw, "refresh")
        user = await self.repo.get_user(uuid.UUID(payload["sub"]))
        if user is None or not user.is_active:
            raise UnauthorizedError("Invalid or expired refresh token.")
        return self._issue_tokens(user)

    async def forgot_password(self, email: str) -> tuple[User, str] | None:
        user = await self.repo.get_user_by_email(email)
        if not user or not user.is_active:
            return None
        raw, user.password_reset_token = generate_token()
        user.token_send_at = utcnow()
        await self.session.commit()
        return user, raw

    async def reset_password(self, data: ResetPasswordRequest) -> None:
        user = await self.repo.get_by_reset_token(hash_token(data.token))
        if user is None or self._expired(user, timedelta(minutes=self.s.reset_token_minutes)):
            raise DomainError(INVALID_LINK)
        user.password = await hash_password(data.password)
        user.password_reset_token = None
        user.token_send_at = None
        await self.session.commit()