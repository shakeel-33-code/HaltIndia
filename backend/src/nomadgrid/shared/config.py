from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    environment: str = Field(default="local", alias="NOMADGRID_ENV")
    database_url: str = Field(
        default="postgresql+psycopg://nomadgrid:nomadgrid_local_only@localhost:5432/nomadgrid",
        alias="DATABASE_URL",
    )
    cors_allowed_origins: str = Field(
        default="http://localhost:3000",
        alias="CORS_ALLOWED_ORIGINS",
    )
    database_pool_size: int = Field(default=5, alias="DATABASE_POOL_SIZE", ge=1, le=50)
    database_pool_timeout: int = Field(default=10, alias="DATABASE_POOL_TIMEOUT", ge=1, le=120)
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    auth_mode: str = Field(default="managed", alias="AUTH_MODE")
    payment_provider: str = Field(default="fake", alias="PAYMENT_PROVIDER")
    fake_payment_secret: str = Field(
        default="local-fake-payment-secret",
        alias="FAKE_PAYMENT_SECRET",
    )
    razorpay_key_id: str | None = Field(default=None, alias="RAZORPAY_KEY_ID")
    razorpay_key_secret: str | None = Field(default=None, alias="RAZORPAY_KEY_SECRET")
    razorpay_webhook_secret: str | None = Field(default=None, alias="RAZORPAY_WEBHOOK_SECRET")

    @property
    def cors_origins(self) -> list[str]:
        return [item.strip() for item in self.cors_allowed_origins.split(",") if item.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def is_nonproduction(self) -> bool:
        return self.environment.lower() in {"local", "test", "development"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
