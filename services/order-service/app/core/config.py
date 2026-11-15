from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ORDER_", env_file=".env", extra="ignore")

    app_name: str = "order-service"
    environment: str = "local"
    log_level: str = "INFO"
    database_url: str  # required: app refuses to start without it


@lru_cache
def get_settings() -> Settings:
    return Settings()