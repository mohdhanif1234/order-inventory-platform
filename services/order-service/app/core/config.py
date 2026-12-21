from pydantic import Field
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", env_file=".env", extra="ignore")

    app_name: str = "order-service"
    environment: str = "local"
    log_level: str = "INFO"
    database_url: str  # required: app refuses to start without it
    jwt_secret: str = Field(..., min_length=32, validation_alias="ORDER_JWT_SECRET")
    jwt_algorithm: str = "HS256"

    kafka_bootstrap_servers: str = Field(
        ..., validation_alias="ORDER_KAFKA_BOOTSTRAP_SERVERS"
    )
    kafka_client_id: str = "order-service"


@lru_cache
def get_settings() -> Settings:
    return Settings()