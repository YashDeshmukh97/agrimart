from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.metrics import check_redis_status
from app.db.session import get_db
from app.schemas.common import HealthResponse, LivenessResponse, ReadinessResponse
from app.services.health_service import check_database_connection

router = APIRouter(tags=["Health"])


@router.get(
    "/health/live",
    response_model=LivenessResponse,
    summary="Process liveness probe (does not query downstream stores)",
)
def liveness_check() -> LivenessResponse:
    """Confirm the API process is running and able to respond to HTTP requests."""
    return LivenessResponse(status="ok")


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Dependency readiness probe across PostgreSQL and Redis",
)
def readiness_check(db: Session = Depends(get_db)) -> ReadinessResponse | JSONResponse:
    """Verify required downstream dependencies (PostgreSQL and Redis if configured)."""
    db_ok = check_database_connection(db)
    redis_status = check_redis_status()
    redis_required = settings.resolved_rate_limit_backend == "redis"
    ready = db_ok and (not redis_required or redis_status == "connected")

    payload = ReadinessResponse(
        status="ready" if ready else "degraded",
        database="connected" if db_ok else "unavailable",
        redis=redis_status,  # type: ignore[arg-type]
        rate_limit_backend=settings.resolved_rate_limit_backend,
        environment=settings.APP_ENV,
    )
    if not ready:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )
    return payload


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check API and PostgreSQL connectivity",
)
def health_check(db: Session = Depends(get_db)) -> HealthResponse | JSONResponse:
    """Return service and database connectivity status."""
    db_ok = check_database_connection(db)
    payload = HealthResponse(
        status="ok" if db_ok else "degraded",
        database="connected" if db_ok else "unavailable",
        environment=settings.APP_ENV,
    )
    if not db_ok:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )
    return payload
