from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.api.v1.router import api_v1_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import logger
from app.core.rate_limiter import reset_rate_limiter_cache
from app.core.security import hash_password
from app.core.security_middleware import SecurityHardeningMiddleware
from app.db.session import SessionLocal
from app.models.user import User


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info(
        "Starting %s in '%s' environment (rate_limiter=%s, payment_mode=%s, log_format=%s)",
        settings.APP_NAME,
        settings.APP_ENV,
        settings.resolved_rate_limit_backend,
        settings.PAYMENT_MODE,
        settings.LOG_FORMAT,
    )
    if settings.ADMIN_BOOTSTRAP_PASSWORD.strip():
        try:
            with SessionLocal() as db:
                existing_admin = db.scalar(select(User.id).where(User.role == "admin"))
                if existing_admin is None:
                    db.add(
                        User(
                            full_name="Agrimart Admin",
                            phone=settings.ADMIN_BOOTSTRAP_PHONE,
                            email=settings.ADMIN_BOOTSTRAP_EMAIL,
                            password_hash=hash_password(settings.ADMIN_BOOTSTRAP_PASSWORD.strip()),
                            role="admin",
                            preferred_language="en",
                            state="Maharashtra",
                            district="Pune",
                            verification_status="verified",
                            is_active=True,
                        )
                    )
                    db.commit()
                    logger.info("Bootstrapped initial admin account (phone=%s)", settings.ADMIN_BOOTSTRAP_PHONE)
        except Exception as exc:
            logger.warning("Admin bootstrap skipped: %s", type(exc).__name__)
    yield
    reset_rate_limiter_cache()
    logger.info("Shutting down %s gracefully", settings.APP_NAME)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    is_prod = settings.APP_ENV == "production"
    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        description="Agrimart — AI-powered Agricultural Market Access REST API",
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(SecurityHardeningMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Accept",
            "Origin",
            "Idempotency-Key",
            "X-Request-ID",
        ],
        expose_headers=["X-Request-ID", "Content-Disposition"],
    )

    register_exception_handlers(app)
    app.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()
