from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ErrorResponse(BaseModel):
    detail: str
    code: str
    errors: Any = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["connected", "unavailable"]
    environment: str
    version: str = "0.1.0"


class LivenessResponse(BaseModel):
    status: Literal["ok"]
    version: str = "0.1.0"


class ReadinessResponse(BaseModel):
    status: Literal["ready", "degraded"]
    database: Literal["connected", "unavailable"]
    redis: Literal["connected", "unavailable", "not_configured"]
    rate_limit_backend: Literal["memory", "redis"]
    environment: str
    version: str = "0.1.0"


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int
