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
    oidc_issuer: str | None = Field(default=None, alias="OIDC_ISSUER")
    oidc_audience: str | None = Field(default=None, alias="OIDC_AUDIENCE")
    oidc_jwks_url: str | None = Field(default=None, alias="OIDC_JWKS_URL")
    oidc_allowed_algorithms: str = Field(default="RS256", alias="OIDC_ALLOWED_ALGORITHMS")
    oidc_jwks_cache_seconds: int = Field(
        default=300, alias="OIDC_JWKS_CACHE_SECONDS", ge=30, le=86400
    )

    payment_provider: str = Field(default="fake", alias="PAYMENT_PROVIDER")
    fake_payment_secret: str = Field(
        default="local-fake-payment-secret",
        alias="FAKE_PAYMENT_SECRET",
    )
    razorpay_key_id: str | None = Field(default=None, alias="RAZORPAY_KEY_ID")
    razorpay_key_secret: str | None = Field(default=None, alias="RAZORPAY_KEY_SECRET")
    razorpay_webhook_secret: str | None = Field(default=None, alias="RAZORPAY_WEBHOOK_SECRET")

    routing_provider: str = Field(default="fake", alias="ROUTING_PROVIDER")
    routing_osrm_base_url: str | None = Field(default=None, alias="ROUTING_OSRM_BASE_URL")
    routing_osrm_fallback_base_url: str | None = Field(
        default=None, alias="ROUTING_OSRM_FALLBACK_BASE_URL"
    )
    routing_osrm_profile: str = Field(default="driving", alias="ROUTING_OSRM_PROFILE")
    routing_timeout_seconds: float = Field(
        default=8.0, alias="ROUTING_TIMEOUT_SECONDS", ge=1.0, le=30.0
    )
    routing_cache_enabled: bool = Field(default=True, alias="ROUTING_CACHE_ENABLED")
    routing_cache_ttl_seconds: int = Field(
        default=900, alias="ROUTING_CACHE_TTL_SECONDS", ge=30, le=86400
    )

    pilot_enabled: bool = Field(default=False, alias="PILOT_ENABLED")
    pilot_corridor_code: str | None = Field(default=None, alias="PILOT_CORRIDOR_CODE")
    pilot_corridor_name: str | None = Field(default=None, alias="PILOT_CORRIDOR_NAME")
    pilot_min_latitude: float | None = Field(
        default=None, alias="PILOT_MIN_LATITUDE", ge=-90, le=90
    )
    pilot_min_longitude: float | None = Field(
        default=None, alias="PILOT_MIN_LONGITUDE", ge=-180, le=180
    )
    pilot_max_latitude: float | None = Field(
        default=None, alias="PILOT_MAX_LATITUDE", ge=-90, le=90
    )
    pilot_max_longitude: float | None = Field(
        default=None, alias="PILOT_MAX_LONGITUDE", ge=-180, le=180
    )
    pilot_support_mode: str = Field(default="concierge", alias="PILOT_SUPPORT_MODE")
    pilot_stage: str = Field(default="prelaunch", alias="PILOT_STAGE")
    pilot_min_published_supply: int = Field(
        default=5, alias="PILOT_MIN_PUBLISHED_SUPPLY", ge=0, le=100000
    )
    pilot_min_stage_gate_searches: int = Field(
        default=20, alias="PILOT_MIN_STAGE_GATE_SEARCHES", ge=0, le=1000000
    )
    pilot_min_search_success_rate: float = Field(
        default=0.70, alias="PILOT_MIN_SEARCH_SUCCESS_RATE", ge=0, le=1
    )
    pilot_min_confirmed_bookings: int = Field(
        default=5, alias="PILOT_MIN_CONFIRMED_BOOKINGS", ge=0, le=1000000
    )
    pilot_max_critical_open_cases: int = Field(
        default=0, alias="PILOT_MAX_CRITICAL_OPEN_CASES", ge=0, le=10000
    )
    pilot_min_active_participants: int = Field(
        default=5, alias="PILOT_MIN_ACTIVE_PARTICIPANTS", ge=0, le=100000
    )
    pilot_min_completed_participants: int = Field(
        default=3, alias="PILOT_MIN_COMPLETED_PARTICIPANTS", ge=0, le=100000
    )
    pilot_max_cancellation_rate: float = Field(
        default=0.20, alias="PILOT_MAX_CANCELLATION_RATE", ge=0, le=1
    )
    pilot_min_economic_bookings: int = Field(
        default=5, alias="PILOT_MIN_ECONOMIC_BOOKINGS", ge=0, le=1000000
    )
    pilot_min_contribution_margin_per_booking_minor: int = Field(
        default=0,
        alias="PILOT_MIN_CONTRIBUTION_MARGIN_PER_BOOKING_MINOR",
        ge=-1000000000,
        le=1000000000,
    )
    pilot_max_payment_cost_bps: int = Field(
        default=500, alias="PILOT_MAX_PAYMENT_COST_BPS", ge=0, le=10000
    )
    pilot_max_support_minutes_per_booking: float = Field(
        default=30.0,
        alias="PILOT_MAX_SUPPORT_MINUTES_PER_BOOKING",
        ge=0,
        le=100000,
    )
    pilot_max_economic_refund_rate: float = Field(
        default=0.20, alias="PILOT_MAX_ECONOMIC_REFUND_RATE", ge=0, le=1
    )
    pilot_min_fee_observations: int = Field(
        default=5, alias="PILOT_MIN_FEE_OBSERVATIONS", ge=0, le=100000
    )

    valkey_url: str = Field(default="redis://localhost:6379/0", alias="VALKEY_URL")
    trusted_proxy_cidrs: str = Field(default="", alias="TRUSTED_PROXY_CIDRS")
    rate_limit_enabled: bool = Field(default=True, alias="RATE_LIMIT_ENABLED")
    rate_limit_public_per_minute: int = Field(
        default=120, alias="RATE_LIMIT_PUBLIC_PER_MINUTE", ge=1, le=10000
    )
    rate_limit_authenticated_read_per_minute: int = Field(
        default=300, alias="RATE_LIMIT_AUTH_READ_PER_MINUTE", ge=1, le=10000
    )
    rate_limit_authenticated_write_per_minute: int = Field(
        default=120, alias="RATE_LIMIT_AUTH_WRITE_PER_MINUTE", ge=1, le=10000
    )
    rate_limit_financial_per_minute: int = Field(
        default=30, alias="RATE_LIMIT_FINANCIAL_PER_MINUTE", ge=1, le=10000
    )

    object_storage_provider: str = Field(default="local", alias="OBJECT_STORAGE_PROVIDER")
    object_storage_bucket: str | None = Field(default=None, alias="OBJECT_STORAGE_BUCKET")
    object_storage_region: str | None = Field(default=None, alias="OBJECT_STORAGE_REGION")
    object_storage_endpoint_url: str | None = Field(
        default=None, alias="OBJECT_STORAGE_ENDPOINT_URL"
    )
    object_storage_public_base_url: str | None = Field(
        default=None, alias="OBJECT_STORAGE_PUBLIC_BASE_URL"
    )
    media_upload_expiry_seconds: int = Field(
        default=900, alias="MEDIA_UPLOAD_EXPIRY_SECONDS", ge=60, le=3600
    )
    media_download_expiry_seconds: int = Field(
        default=900, alias="MEDIA_DOWNLOAD_EXPIRY_SECONDS", ge=60, le=3600
    )
    media_max_input_bytes: int = Field(
        default=15_000_000, alias="MEDIA_MAX_INPUT_BYTES", ge=1_000_000, le=50_000_000
    )
    media_max_pixels: int = Field(
        default=40_000_000, alias="MEDIA_MAX_PIXELS", ge=1_000_000, le=100_000_000
    )

    otel_enabled: bool = Field(default=False, alias="OTEL_ENABLED")
    otel_service_name: str = Field(default="nomadgrid-api", alias="OTEL_SERVICE_NAME")
    otel_exporter_otlp_endpoint: str | None = Field(
        default=None, alias="OTEL_EXPORTER_OTLP_ENDPOINT"
    )

    @property
    def cors_origins(self) -> list[str]:
        return [item.strip() for item in self.cors_allowed_origins.split(",") if item.strip()]

    @property
    def oidc_algorithms(self) -> tuple[str, ...]:
        return tuple(
            item.strip() for item in self.oidc_allowed_algorithms.split(",") if item.strip()
        )

    @property
    def trusted_proxy_networks(self) -> tuple[str, ...]:
        return tuple(item.strip() for item in self.trusted_proxy_cidrs.split(",") if item.strip())

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def is_nonproduction(self) -> bool:
        return self.environment.lower() in {"local", "test", "development"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
