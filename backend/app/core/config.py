"""Application configuration loaded from environment variables.

All runtime configuration lives here so that no other module reads ``os.environ``
directly. Inject :func:`get_settings` (cached) wherever configuration is needed.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly-typed application settings (12-factor)."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Application
    app_name: str = "Soma Delivery"
    environment: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"
    # NoDecode: skip pydantic-settings' automatic JSON decode so the
    # comma-separated string form is handled by _split_origins below.
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["*"])

    # Security
    jwt_secret: str = "change-me-in-production-please"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 43_200  # 30 days

    # Database — async driver
    database_url: str = "postgresql+asyncpg://soma:soma@localhost:5432/soma"

    # Providers
    providers_live: bool = False

    twilio_account_sid: str | None = None
    twilio_auth_token: str | None = None
    twilio_verify_service_sid: str | None = None

    google_maps_api_key: str | None = None

    paystack_base_url: str = "https://api.paystack.co"
    paystack_secret_key: str | None = None

    # Pricing (GH₵)
    pricing_base_fare: float = 10.0
    pricing_per_km: float = 1.94
    pricing_service_fee: float = 2.0
    pricing_min_fare: float = 12.0

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """Accept a comma-separated string from the environment."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @property
    def sync_database_url(self) -> str:
        """Synchronous URL for Alembic migrations (strips the async driver marker)."""
        return self.database_url.replace("+asyncpg", "").replace("+aiosqlite", "")

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    """Return a cached settings instance (one read of the environment per process)."""
    return Settings()
