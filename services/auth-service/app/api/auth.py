from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Cookie, Query, Request, Response, status

from app.api.deps import CurrentUser, Svc
from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError
from app.core.rate_limit import limiter
from app.schemas.auth import (
    EmailRequest, LoginRequest, MessageResponse, RegisterRequest, ResetPasswordRequest, UserRead,
)
from app.services.email_service import send_reset_email, send_verification_email

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _cookie_opts() -> dict[str, Any]:
    s = get_settings()
    return {"httponly": True, "secure": s.cookie_secure, "samesite": s.cookie_samesite,
            "domain": s.cookie_domain}


def _set_cookies(res: Response, access: str, refresh: str) -> None:
    s = get_settings()
    res.set_cookie("access_token", access, max_age=s.access_token_minutes * 60, path="/", **_cookie_opts())
    # refresh cookie is only ever sent to /api/v1/auth routes
    res.set_cookie("refresh_token", refresh, max_age=s.refresh_token_days * 86400,
                   path="/api/v1/auth", **_cookie_opts())


def _clear_cookies(res: Response) -> None:
    o = _cookie_opts()
    res.delete_cookie("access_token", path="/", domain=o["domain"])
    res.delete_cookie("refresh_token", path="/api/v1/auth", domain=o["domain"])


@router.post("/register", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
async def register(request: Request, body: RegisterRequest, bg: BackgroundTasks, svc: Svc):
    user, token = await svc.register(body)
    bg.add_task(send_verification_email, user.email, user.first_name, token)
    return MessageResponse(message="Registered. Please check your email to verify your account.")


@router.get("/verify-email", response_model=MessageResponse)
async def verify_email(svc: Svc, token: Annotated[str, Query(min_length=20, max_length=200)]):
    await svc.verify_email(token)
    return MessageResponse(message="Email verified. You can now log in.")


@router.post("/resend-verification", response_model=MessageResponse)
@limiter.limit("3/minute")
async def resend_verification(request: Request, body: EmailRequest, bg: BackgroundTasks, svc: Svc):
    if result := await svc.resend_verification(body.email):
        bg.add_task(send_verification_email, result[0].email, result[0].first_name, result[1])
    return MessageResponse(message="If that account needs verification, an email has been sent.")


@router.post("/login", response_model=UserRead)
@limiter.limit("10/minute")
async def login(request: Request, body: LoginRequest, response: Response, svc: Svc):
    user, access, refresh = await svc.login(body)
    _set_cookies(response, access, refresh)
    return user


@router.post("/refresh", response_model=MessageResponse)
async def refresh(
    response: Response, svc: Svc, refresh_token: Annotated[str | None, Cookie()] = None
):
    if not refresh_token:
        raise UnauthorizedError("Refresh token missing.")
    access, new_refresh = await svc.refresh(refresh_token)
    _set_cookies(response, access, new_refresh)
    return MessageResponse(message="Token refreshed.")


@router.post("/logout", response_model=MessageResponse)
async def logout(response: Response):
    _clear_cookies(response)
    return MessageResponse(message="Logged out.")


@router.post("/forgot-password", response_model=MessageResponse)
@limiter.limit("3/minute")
async def forgot_password(request: Request, body: EmailRequest, bg: BackgroundTasks, svc: Svc):
    if result := await svc.forgot_password(body.email):
        bg.add_task(send_reset_email, result[0].email, result[0].first_name, result[1])
    return MessageResponse(message="If that email exists, a reset link has been sent.")


@router.post("/reset-password", response_model=MessageResponse)
@limiter.limit("5/minute")
async def reset_password(request: Request, body: ResetPasswordRequest, svc: Svc):
    await svc.reset_password(body)
    return MessageResponse(message="Password reset successful. Please log in.")


@router.get("/me", response_model=UserRead)
async def me(user: CurrentUser):
    return user