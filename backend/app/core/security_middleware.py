from contextvars import ContextVar
import re
import time
import uuid

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
import jwt
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.config import settings
from app.core.exceptions import build_error_payload
from app.core.logging import logger
from app.core.metrics import metrics_registry
from app.core.rate_limiter import (
    RateLimitBackendUnavailable,
    extract_client_ip,
    get_rate_limiter_backend,
    reset_rate_limiter_cache,
)
from app.core.security import decode_token

_request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)
_VALID_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9\-_.]{8,64}$")


def get_request_id() -> str | None:
    """Return the active request correlation ID if inside an HTTP request context."""
    return _request_id_ctx.get()


def clear_rate_limit_buckets() -> None:
    """Reset in-memory/Redis rate-limit buckets cleanly (primarily for automated tests)."""
    backend = get_rate_limiter_backend()
    backend.clear()
    reset_rate_limiter_cache()


_CSV_MULTIPART_OVERHEAD_BYTES = 16_384


def _max_request_body_bytes(path: str, method: str) -> int:
    """Return per-route max body size so CSV and crop image uploads succeed."""
    prefix = settings.API_V1_PREFIX
    if method == "POST" and path == f"{prefix}/admin/mandi-prices/import-csv":
        return settings.MAX_CSV_UPLOAD_BYTES + _CSV_MULTIPART_OVERHEAD_BYTES
    if method == "POST" and path == f"{prefix}/crops/upload-image":
        return settings.MAX_CROP_IMAGE_UPLOAD_BYTES + _CSV_MULTIPART_OVERHEAD_BYTES
    return settings.MAX_REQUEST_BODY_BYTES


def _rate_limit_rule(path: str, method: str) -> tuple[str, int, bool] | None:
    """Return (scope, limit_per_minute, use_user_secondary_key) if endpoint is throttled."""
    if method == "OPTIONS":
        return None
    prefix = settings.API_V1_PREFIX
    if path in (f"{prefix}/auth/login", f"{prefix}/auth/register", f"{prefix}/auth/refresh"):
        return ("auth", settings.RATE_LIMIT_AUTH_PER_MINUTE, False)
    if path == f"{prefix}/profile/password" and method == "PUT":
        return ("password_change", settings.RATE_LIMIT_PASSWORD_CHANGE_PER_MINUTE, True)
    if path.startswith(f"{prefix}/payments/") and method in ("POST", "PATCH"):
        return ("payments", settings.RATE_LIMIT_PAYMENT_PER_MINUTE, True)
    if path.startswith(f"{prefix}/admin/reports/") and path.endswith("/export"):
        return ("admin_export", settings.RATE_LIMIT_ADMIN_EXPORT_PER_MINUTE, True)
    if path.startswith(f"{prefix}/ai/") and method in ("POST", "DELETE"):
        return ("ai", settings.RATE_LIMIT_AI_PER_MINUTE, True)
    return None


def _extract_verified_user_id(request: Request) -> str | None:
    """Extract verified user subject from Bearer token if valid; never trusts unverified claims."""
    auth_header = request.headers.get("Authorization", "").strip()
    if not auth_header.lower().startswith("bearer "):
        return None
    token = auth_header[7:].strip()
    if not token:
        return None
    try:
        decoded = decode_token(token)
        sub = decoded.get("sub")
        return str(sub) if sub else None
    except (jwt.PyJWTError, ValueError):
        return None


def _check_rate_limit(request: Request, scope: str, limit: int, use_user_key: bool) -> tuple[bool, int]:
    backend = get_rate_limiter_backend()
    client_ip = extract_client_ip(request)
    allowed, retry_after = backend.check_and_increment(f"{scope}:ip:{client_ip}", limit=limit)
    if not allowed:
        return False, retry_after

    if use_user_key:
        user_id = _extract_verified_user_id(request)
        if user_id:
            allowed_u, retry_u = backend.check_and_increment(
                f"{scope}:user:{user_id}", limit=limit
            )
            if not allowed_u:
                return False, retry_u
    return True, 0


class SecurityHardeningMiddleware(BaseHTTPMiddleware):
    """
    Centralized HTTP hardening middleware providing:
    - Request correlation ID (`X-Request-ID`)
    - Max request payload cap (`MAX_REQUEST_BODY_BYTES`)
    - Distributed Redis or process-local sliding-window rate limiting with fail mode & trusted proxy support
    - Structured request/latency logging & operational metrics
    - Defensive security response headers (`X-Content-Type-Options`, `X-Frame-Options`, etc.)
    """

    def _apply_security_headers(self, request: Request, response: Response, req_id: str) -> Response:
        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(self), camera=(), microphone=()"

        if request.url.path.startswith(f"{settings.API_V1_PREFIX}/auth") or request.url.path.startswith(
            f"{settings.API_V1_PREFIX}/admin"
        ):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"
        return response

    def _log_completed_request(
        self,
        *,
        request: Request,
        req_id: str,
        status_code: int,
        duration_ms: float,
        error_code: str | None = None,
    ) -> None:
        metrics_registry.record_request(status_code=status_code, duration_ms=duration_ms)
        path = request.url.path
        if status_code < 400 and path == f"{settings.API_V1_PREFIX}/health/live":
            return

        extra = {
            "request_id": req_id,
            "method": request.method,
            "route": path,
            "status_code": status_code,
            "duration_ms": round(duration_ms, 2),
            "error_code": error_code,
        }
        msg = f"{request.method} {path} -> {status_code} ({round(duration_ms, 2)}ms)"
        if status_code >= 500:
            logger.error(msg, extra=extra)
        elif status_code >= 400:
            logger.warning(msg, extra=extra)
        else:
            logger.info(msg, extra=extra)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        start_time = time.perf_counter()
        incoming_req_id = request.headers.get("X-Request-ID", "").strip()
        req_id = (
            incoming_req_id
            if _VALID_REQUEST_ID_RE.match(incoming_req_id)
            else str(uuid.uuid4())
        )
        token = _request_id_ctx.set(req_id)
        try:
            # 1. Payload size guard before handler reads large JSON/multipart payloads
            max_bytes = _max_request_body_bytes(request.url.path, request.method)
            content_length_raw = request.headers.get("Content-Length")
            if content_length_raw:
                try:
                    content_length = int(content_length_raw)
                except ValueError:
                    content_length = -1
                if content_length > max_bytes or content_length < 0:
                    resp = JSONResponse(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        content=build_error_payload(
                            detail=f"Request body exceeds maximum allowed size ({max_bytes} bytes).",
                            code="PAYLOAD_TOO_LARGE",
                        ),
                    )
                    self._apply_security_headers(request, resp, req_id)
                    self._log_completed_request(
                        request=request,
                        req_id=req_id,
                        status_code=resp.status_code,
                        duration_ms=(time.perf_counter() - start_time) * 1000,
                        error_code="PAYLOAD_TOO_LARGE",
                    )
                    return resp
            elif request.method in ("POST", "PUT", "PATCH"):
                body = await request.body()
                if len(body) > max_bytes:
                    resp = JSONResponse(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        content=build_error_payload(
                            detail=f"Request body exceeds maximum allowed size ({max_bytes} bytes).",
                            code="PAYLOAD_TOO_LARGE",
                        ),
                    )
                    self._apply_security_headers(request, resp, req_id)
                    self._log_completed_request(
                        request=request,
                        req_id=req_id,
                        status_code=resp.status_code,
                        duration_ms=(time.perf_counter() - start_time) * 1000,
                        error_code="PAYLOAD_TOO_LARGE",
                    )
                    return resp

            # 2. Sliding-window throttling (Redis Lua shared store or process-local memory)
            if settings.RATE_LIMIT_ENABLED:
                rule = _rate_limit_rule(request.url.path, request.method)
                if rule is not None:
                    scope, limit, use_user_key = rule
                    try:
                        allowed, retry_after = _check_rate_limit(
                            request, scope, limit, use_user_key
                        )
                    except RateLimitBackendUnavailable as exc:
                        metrics_registry.record_rate_limit_backend_error()
                        logger.warning(
                            "Rate-limiter backend unavailable (%s); fail_mode=%s",
                            str(exc),
                            settings.RATE_LIMIT_FAIL_MODE,
                            extra={
                                "request_id": req_id,
                                "method": request.method,
                                "route": request.url.path,
                                "error_code": "RATE_LIMITER_UNAVAILABLE",
                            },
                        )
                        if settings.RATE_LIMIT_FAIL_MODE == "closed":
                            resp = JSONResponse(
                                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                                content=build_error_payload(
                                    detail="Rate-limiting service is temporarily unavailable. Please retry shortly.",
                                    code="RATE_LIMITER_UNAVAILABLE",
                                ),
                                headers={"Retry-After": "5"},
                            )
                            self._apply_security_headers(request, resp, req_id)
                            self._log_completed_request(
                                request=request,
                                req_id=req_id,
                                status_code=resp.status_code,
                                duration_ms=(time.perf_counter() - start_time) * 1000,
                                error_code="RATE_LIMITER_UNAVAILABLE",
                            )
                            return resp
                        allowed, retry_after = True, 0

                    if not allowed:
                        metrics_registry.record_rate_limit_rejection(scope)
                        resp = JSONResponse(
                            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            content=build_error_payload(
                                detail="Too many requests. Please wait briefly before retrying.",
                                code="RATE_LIMIT_EXCEEDED",
                            ),
                            headers={"Retry-After": str(retry_after)},
                        )
                        self._apply_security_headers(request, resp, req_id)
                        self._log_completed_request(
                            request=request,
                            req_id=req_id,
                            status_code=resp.status_code,
                            duration_ms=(time.perf_counter() - start_time) * 1000,
                            error_code="RATE_LIMIT_EXCEEDED",
                        )
                        return resp

            response = await call_next(request)
            self._apply_security_headers(request, response, req_id)
            self._log_completed_request(
                request=request,
                req_id=req_id,
                status_code=response.status_code,
                duration_ms=(time.perf_counter() - start_time) * 1000,
            )
            return response
        finally:
            _request_id_ctx.reset(token)
