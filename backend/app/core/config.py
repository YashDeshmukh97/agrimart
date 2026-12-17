import ipaddress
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

    APP_NAME: str = "Agrimart API"
    APP_ENV: Literal["development", "test", "staging", "production"] = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: Literal["text", "json"] = "text"
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = Field(
        default="postgresql+psycopg://mandimitra:mandimitra_dev_only@localhost:5432/mandimitra"
    )
    DB_POOL_SIZE: int = Field(default=5, ge=1, le=100)
    DB_MAX_OVERFLOW: int = Field(default=10, ge=0, le=200)
    DB_POOL_TIMEOUT: int = Field(default=30, ge=1, le=300)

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
    GEMINI_MODEL: str = "gemini-4-hydrogen"
    AI_REQUEST_TIMEOUT_SECONDS: float = Field(default=45.0, gt=0, le=120)
    AI_MAX_TOOL_ROUNDS: int = Field(default=4, ge=1, le=8)
    AI_MAX_TOOL_CALLS_PER_TURN: int = Field(default=8, ge=1, le=16)
    DATA_GOV_API_KEY: str = ""
    DATA_GOV_API_BASE_URL: str = "https://api.data.gov.in/resource"
    DATA_GOV_MANDI_RESOURCE_ID: str = "9ef84268-d588-465a-a308-a864a43d0070"
    DATA_GOV_HTTP_TIMEOUT_SECONDS: float = Field(default=15.0, gt=0, le=60)
    DATA_GOV_MAX_RETRIES: int = Field(default=2, ge=0, le=5)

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

    # Phase 10 / 11: Security Hardening, Trusted Proxies & Distributed Rate Limiting
    MAX_REQUEST_BODY_BYTES: int = Field(default=1_048_576, gt=0)
    MAX_CSV_UPLOAD_BYTES: int = Field(default=2_097_152, gt=0)
    MAX_CROP_IMAGE_UPLOAD_BYTES: int = Field(default=5_242_880, gt=0)
    UPLOAD_DIR: str = "uploads"
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_BACKEND: Literal["auto", "memory", "redis"] = "auto"
    RATE_LIMIT_FAIL_MODE: Literal["open", "closed"] = "open"
    REDIS_URL: str = ""
    RATE_LIMIT_REDIS_KEY_PREFIX: str = "mandimitra:rl"
    RATE_LIMIT_REDIS_SOCKET_TIMEOUT: float = Field(default=1.0, gt=0)
    RATE_LIMIT_AUTH_PER_MINUTE: int = Field(default=60, gt=0)
    RATE_LIMIT_PASSWORD_CHANGE_PER_MINUTE: int = Field(default=10, gt=0)
    RATE_LIMIT_PAYMENT_PER_MINUTE: int = Field(default=60, gt=0)
    RATE_LIMIT_ADMIN_EXPORT_PER_MINUTE: int = Field(default=30, gt=0)
    RATE_LIMIT_AI_PER_MINUTE: int = Field(default=30, gt=0)
    TRUSTED_PROXY_CIDRS: str = ""
    ADMIN_BOOTSTRAP_PASSWORD: str = ""
    ADMIN_BOOTSTRAP_PHONE: str = "9800000001"
    ADMIN_BOOTSTRAP_EMAIL: str = "admin@agrimart.app"

    @model_validator(mode="after")
    def validate_payment_and_infra_settings(self) -> "Settings":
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

        if self.RATE_LIMIT_BACKEND == "redis" and not self.REDIS_URL.strip():
            raise ValueError(
                "RATE_LIMIT_BACKEND='redis' requires a non-empty REDIS_URL."
            )

        if self.APP_ENV in ("staging", "production"):
            origins = self.cors_origins_list
            if not origins or "*" in origins:
                raise ValueError(
                    f"{self.APP_ENV.title()} requires explicit non-wildcard CORS_ORIGINS."
                )

        if self.APP_ENV == "production":
            if "mandimitra_dev_only" in self.DATABASE_URL:
                raise ValueError(
                    "Production must not use default development PostgreSQL credentials."
                )

        return self

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or "://" not in cleaned:
            raise ValueError("DATABASE_URL must be a valid SQLAlchemy connection URI.")
        if cleaned.startswith("postgres://"):
            cleaned = "postgresql+psycopg://" + cleaned[len("postgres://") :]
        elif cleaned.startswith("postgresql://"):
            cleaned = "postgresql+psycopg://" + cleaned[len("postgresql://") :]
        return cleaned

    @field_validator("TRUSTED_PROXY_CIDRS")
    @classmethod
    def validate_trusted_proxy_cidrs(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            return ""
        for part in cleaned.split(","):
            cidr = part.strip()
            if cidr:
                ipaddress.ip_network(cidr, strict=False)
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

    @field_validator("GEMINI_MODEL")
    @classmethod
    def validate_gemini_model(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("GEMINI_MODEL must not be empty.")
        return cleaned

    @property
    def is_ai_configured(self) -> bool:
        return bool(self.GEMINI_API_KEY.strip())

    @property
    def is_data_gov_configured(self) -> bool:
        return bool(self.DATA_GOV_API_KEY.strip())

    @property
    def is_payment_gateway_configured(self) -> bool:
        return bool(self.RAZORPAY_KEY_ID.strip() and self.RAZORPAY_KEY_SECRET.strip())

    @property
    def is_payment_webhook_configured(self) -> bool:
        return bool(self.RAZORPAY_WEBHOOK_SECRET.strip())

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def trusted_proxy_networks(
        self,
    ) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
        nets: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
        for part in self.TRUSTED_PROXY_CIDRS.split(","):
            cidr = part.strip()
            if cidr:
                nets.append(ipaddress.ip_network(cidr, strict=False))
        return tuple(nets)

    @property
    def resolved_rate_limit_backend(self) -> Literal["memory", "redis"]:
        if self.RATE_LIMIT_BACKEND == "redis":
            return "redis"
        if self.RATE_LIMIT_BACKEND == "memory":
            return "memory"
        return "redis" if self.REDIS_URL.strip() else "memory"


settings = Settings()
