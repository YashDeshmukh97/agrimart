from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import logger


class AppException(Exception):
    """Base application exception producing standardized error envelopes."""

    def __init__(
        self,
        detail: str,
        code: str = "APPLICATION_ERROR",
        status_code: int = status.HTTP_400_BAD_REQUEST,
        errors: Any = None,
    ) -> None:
        self.detail = detail
        self.code = code
        self.status_code = status_code
        self.errors = errors
        super().__init__(detail)


def build_error_payload(detail: str, code: str, errors: Any = None) -> dict[str, Any]:
    return {
        "detail": detail,
        "code": code,
        "errors": errors,
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers matching docs/API_DOCUMENTATION.md."""

    @app.exception_handler(AppException)
    async def app_exception_handler(_request: Request, exc: AppException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_payload(exc.detail, exc.code, exc.errors),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else "HTTP error occurred."
        code_map = {
            400: "BAD_REQUEST",
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            409: "CONFLICT",
            422: "VALIDATION_ERROR",
            501: "NOT_IMPLEMENTED",
            503: "SERVICE_UNAVAILABLE",
        }
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_payload(
                detail=detail,
                code=code_map.get(exc.status_code, f"HTTP_{exc.status_code}"),
                errors=None if isinstance(exc.detail, str) else exc.detail,
            ),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        formatted_errors = [
            {
                "field": ".".join(str(loc) for loc in err.get("loc", [])),
                "message": err.get("msg", "Invalid value"),
                "type": err.get("type", "value_error"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=build_error_payload(
                detail="Request validation failed.",
                code="VALIDATION_ERROR",
                errors=formatted_errors,
            ),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=build_error_payload(
                detail="An unexpected internal server error occurred.",
                code="INTERNAL_SERVER_ERROR",
                errors=None,
            ),
        )
