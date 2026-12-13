from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="NOTIFICATION_", env_file=".env", extra="ignore")

    app_name: str = "notification-service"
    log_level: str = "INFO"
    database_url: str
    kafka_bootstrap_servers: str
    kafka_group_id: str = "notification-service"
    kafka_topics: list[str] = ["order-events"]
    max_attempts: int = 5


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]