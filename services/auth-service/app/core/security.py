import asyncio
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError

_ph = PasswordHasher()
DUMMY_HASH = _ph.hash("dummy-password")  # equalises login timing for unknown emails


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_ph.hash, password)


async def verify_password(password: str, hashed: str) -> bool:
    try:
        return await asyncio.to_thread(_ph.verify, hashed, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def generate_token() -> tuple[str, str]:
    """Returns (raw token for the email link, hash to store in DB)."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def create_jwt(sub: str, token_type: str, ttl: timedelta, jti: str | None = None, **claims: Any) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": sub, "type": token_type, "iat": now, "exp": now + ttl,
        "jti": jti or uuid.uuid4().hex, **claims,
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_jwt(token: str, expected_type: str) -> dict[str, Any]:
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Invalid or expired token.") from exc
    if payload.get("type") != expected_type:
        raise UnauthorizedError("Invalid token type.")
    return payload