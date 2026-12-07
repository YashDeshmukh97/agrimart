from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_NAME: str = "MandiMitra API"
    APP_ENV: Literal["development", "test", "staging", "production"] = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = Field(
        default="postgresql+psycopg://mandimitra:mandimitra_dev_only@localhost:5432/mandimitra"
    )

    JWT_SECRET_KEY: str = Field(default="dev-only-insecure-change-me-32chars-minimum")
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "mandimitra-api"
    JWT_AUDIENCE: str = "mandimitra-clients"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, gt=0)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, gt=0)

    CORS_ORIGINS: str = (
        "http://localhost:5173,http://127.0.0.1:5173,https://localhost,capacitor://localhost"
    )

    GEMINI_API_KEY: str = ""
    DATA_GOV_API_KEY: str = ""

    # Phase 8: Payment Gateway Integration (Test Mode by default; never hardcode secrets)
    PAYMENT_PROVIDER: Literal["razorpay"] = "razorpay"
    PAYMENT_MODE: Literal["test", "live"] = "test"
    PAYMENT_ALLOW_LIVE: bool = False
    PAYMENT_CURRENCY: Literal["INR"] = "INR"
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""
    RAZORPAY_API_BASE_URL: str = "https://api.razorpay.com/v1"
    PAYMENT_HTTP_TIMEOUT_SECONDS: float = Field(default=15.0, gt=0)

    # Phase 10: Security Hardening & Process-Local Rate Limiting
    MAX_REQUEST_BODY_BYTES: int = Field(default=1_048_576, gt=0)
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_AUTH_PER_MINUTE: int = Field(default=60, gt=0)
    RATE_LIMIT_PAYMENT_PER_MINUTE: int = Field(default=60, gt=0)
    RATE_LIMIT_ADMIN_EXPORT_PER_MINUTE: int = Field(default=30, gt=0)

    @model_validator(mode="after")
    def validate_payment_settings(self) -> "Settings":
        if self.PAYMENT_MODE == "live" and (
            not self.PAYMENT_ALLOW_LIVE or self.APP_ENV != "production"
        ):
            raise ValueError(
                "PAYMENT_MODE='live' is disabled unless APP_ENV='production' and PAYMENT_ALLOW_LIVE=true."
            )

        key_id = self.RAZORPAY_KEY_ID.strip()
        if key_id:
            if self.PAYMENT_MODE == "test" and key_id.startswith("rzp_live_"):
                raise ValueError(
                    "Live Razorpay key ('rzp_live_*') cannot be used when PAYMENT_MODE='test'."
                )
            if self.PAYMENT_MODE == "live" and key_id.startswith("rzp_test_"):
                raise ValueError(
                    "Test Razorpay key ('rzp_test_*') cannot be used when PAYMENT_MODE='live'."
                )
        return self

    @property
    def is_payment_gateway_configured(self) -> bool:
        return bool(self.RAZORPAY_KEY_ID.strip() and self.RAZORPAY_KEY_SECRET.strip())

    @property
    def is_payment_webhook_configured(self) -> bool:
        return bool(self.RAZORPAY_WEBHOOK_SECRET.strip())

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or "://" not in cleaned:
            raise ValueError("DATABASE_URL must be a valid SQLAlchemy connection URI.")
        return cleaned

    @field_validator("JWT_SECRET_KEY")
    @classmethod
    def validate_jwt_secret(cls, value: str, info) -> str:
        cleaned = value.strip()
        if len(cleaned) < 16:
            raise ValueError("JWT_SECRET_KEY must be at least 16 characters long.")
        app_env = info.data.get("APP_ENV", "development")
        if app_env in ("staging", "production") and (
            len(cleaned) < 32 or "change-me" in cleaned or "replace-with" in cleaned
        ):
            raise ValueError(
                f"{app_env.title()} requires a strong 32+ char non-default JWT_SECRET_KEY."
            )
        return cleaned

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


settings = Settings()
