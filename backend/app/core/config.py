"""Application configuration powered by pydantic-settings."""

from functools import lru_cache
from typing import List

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized, environment-driven settings for Zynovate FoodWise AI."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Application
    APP_NAME: str = "Zynovate FoodWise AI API"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # Database
    DATABASE_URL: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/zynovate_foodwise",
        description="PostgreSQL SQLAlchemy connection URL.",
    )
    TEST_DATABASE_URL: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/zynovate_foodwise_test",
        description="Dedicated PostgreSQL URL for Pytest.",
    )
    DB_POOL_SIZE: int = Field(default=10, ge=1)
    DB_MAX_OVERFLOW: int = Field(default=20, ge=0)
    DB_POOL_TIMEOUT: int = Field(default=30, ge=1)
    DB_ECHO: bool = False

    # JWT Security
    JWT_SECRET_KEY: str = Field(
        default="CHANGE_ME_DEV_ONLY_SECRET_KEY_MIN_32_CHARS",
        min_length=16,
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=60, ge=5, le=1440)

    # CORS
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:5173,http://127.0.0.1:3000,http://127.0.0.1:5173"

    # Rate Limiting
    RATE_LIMIT_ENABLED: bool = True
    AUTH_RATE_LIMIT_PER_MINUTE: int = Field(default=20, ge=1)

    # Scheduler & Food Safety Defaults
    SCHEDULER_ENABLED: bool = True
    EXPIRY_CHECK_INTERVAL_SECONDS: int = Field(default=60, ge=10)
    NEAR_EXPIRY_WINDOW_HOURS: int = Field(default=24, ge=1)
    DEFAULT_SAFE_CUTOFF_MINUTES: int = Field(default=60, ge=0)

    # ML Service Integration
    ML_SERVICE_ENABLED: bool = True
    ML_SERVICE_BASE_URL: str = ""
    ML_SERVICE_PREDICT_PATH: str = "/predict"
    ML_SERVICE_API_KEY: str = ""
    ML_SERVICE_TIMEOUT_SECONDS: float = Field(default=10.0, gt=0)

    # Dynamic Pricing Service Integration
    PRICING_SERVICE_ENABLED: bool = True
    PRICING_SERVICE_BASE_URL: str = ""
    PRICING_SERVICE_OPTIMIZE_PATH: str = "/optimize"
    PRICING_SERVICE_API_KEY: str = ""
    PRICING_SERVICE_TIMEOUT_SECONDS: float = Field(default=10.0, gt=0)

    # Telegram Integration
    TELEGRAM_ENABLED: bool = False
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_DEFAULT_CHAT_ID: str = ""
    TELEGRAM_API_BASE_URL: str = "https://api.telegram.org"
    TELEGRAM_TIMEOUT_SECONDS: float = Field(default=10.0, gt=0)

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"

    @field_validator("API_V1_PREFIX")
    @classmethod
    def normalize_prefix(cls, value: str) -> str:
        prefix = value.strip()
        if not prefix.startswith("/"):
            prefix = f"/{prefix}"
        return prefix.rstrip("/")

    @property
    def cors_origins_list(self) -> List[str]:
        origins = [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]
        return origins

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if self.is_production:
            if "CHANGE_ME" in self.JWT_SECRET_KEY.upper() or len(self.JWT_SECRET_KEY) < 32:
                raise ValueError(
                    "JWT_SECRET_KEY must be a non-placeholder secret of at least 32 characters in production."
                )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings singleton."""
    return Settings()


settings = get_settings()
