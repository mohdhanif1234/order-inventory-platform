from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AUTH_", env_file=".env", extra="ignore")

    app_name: str = "auth-service"
    environment: str = "local"
    log_level: str = "INFO"
    database_url: str

    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    verify_token_hours: int = 24
    reset_token_minutes: int = 60

    cookie_secure: bool = False  # true in prod (HTTPS)
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    cookie_domain: str | None = None

    backend_url: str = "http://localhost:8002"
    frontend_url: str = "http://localhost:3000"

    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = False
    smtp_from: str = "no-reply@example.com"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]