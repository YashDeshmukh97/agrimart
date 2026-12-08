from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import logger
from app.core.rate_limiter import reset_rate_limiter_cache
from app.core.security_middleware import SecurityHardeningMiddleware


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
