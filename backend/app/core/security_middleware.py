from collections import defaultdict, deque
from contextvars import ContextVar
import re
import threading
import time
import uuid

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.config import settings
from app.core.exceptions import build_error_payload

_request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)
_VALID_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9\-_.]{8,64}$")

_rate_lock = threading.Lock()
_rate_buckets: dict[str, deque[float]] = defaultdict(deque)


def get_request_id() -> str | None:
    """Return the active request correlation ID if inside an HTTP request context."""
    return _request_id_ctx.get()


def clear_rate_limit_buckets() -> None:
    """Reset process-local rate limit buckets cleanly (primarily for automated tests)."""
    with _rate_lock:
        _rate_buckets.clear()


def _client_ip(request: Request) -> str:
    # Single-process/local fallback: use direct client host (do not trust forged X-Forwarded-For unless behind trusted proxy)
    return request.client.host if request.client and request.client.host else "unknown"


def _rate_limit_rule(path: str, method: str) -> tuple[str, int] | None:
    if method == "OPTIONS":
        return None
    prefix = settings.API_V1_PREFIX
    if path in (f"{prefix}/auth/login", f"{prefix}/auth/register", f"{prefix}/auth/refresh"):
        return ("auth", settings.RATE_LIMIT_AUTH_PER_MINUTE)
    if path.startswith(f"{prefix}/payments/") and method in ("POST", "PATCH"):
        return ("payments", settings.RATE_LIMIT_PAYMENT_PER_MINUTE)
    if path.startswith(f"{prefix}/admin/reports/") and path.endswith("/export"):
        return ("admin_export", settings.RATE_LIMIT_ADMIN_EXPORT_PER_MINUTE)
    return None


def _check_sliding_window(bucket_key: str, limit: int, window_seconds: float = 60.0) -> tuple[bool, int]:
    now = time.monotonic()
    cutoff = now - window_seconds
    with _rate_lock:
        dq = _rate_buckets[bucket_key]
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= limit:
            retry_after = max(1, int(window_seconds - (now - dq[0])) + 1)
            return False, retry_after
        dq.append(now)
        return True, 0


class SecurityHardeningMiddleware(BaseHTTPMiddleware):
    """
    Centralized HTTP hardening middleware providing:
    - Request correlation ID (`X-Request-ID`)
    - Max request payload cap (`MAX_REQUEST_BODY_BYTES`)
    - Process-local sliding-window rate limiting on auth/payment/export endpoints
      (honestly documented as single-process protection, not distributed)
    - Defensive security response headers (`X-Content-Type-Options`, `X-Frame-Options`, etc.)
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming_req_id = request.headers.get("X-Request-ID", "").strip()
        req_id = (
            incoming_req_id
            if _VALID_REQUEST_ID_RE.match(incoming_req_id)
            else str(uuid.uuid4())
        )
        token = _request_id_ctx.set(req_id)
        try:
            # 1. Payload size guard before handler reads large JSON/multipart payloads
            max_bytes = settings.MAX_REQUEST_BODY_BYTES
            content_length_raw = request.headers.get("Content-Length")
            if content_length_raw:
                try:
                    content_length = int(content_length_raw)
                except ValueError:
                    content_length = -1
                if content_length > max_bytes or content_length < 0:
                    return JSONResponse(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        content=build_error_payload(
                            detail=f"Request body exceeds maximum allowed size ({max_bytes} bytes).",
                            code="PAYLOAD_TOO_LARGE",
                        ),
                        headers={"X-Request-ID": req_id},
                    )
            elif request.method in ("POST", "PUT", "PATCH"):
                body = await request.body()
                if len(body) > max_bytes:
                    return JSONResponse(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        content=build_error_payload(
                            detail=f"Request body exceeds maximum allowed size ({max_bytes} bytes).",
                            code="PAYLOAD_TOO_LARGE",
                        ),
                        headers={"X-Request-ID": req_id},
                    )

            # 2. Process-local sliding-window throttling on sensitive endpoints
            if settings.RATE_LIMIT_ENABLED:
                rule = _rate_limit_rule(request.url.path, request.method)
                if rule is not None:
                    scope, limit = rule
                    allowed, retry_after = _check_sliding_window(
                        f"{scope}:{_client_ip(request)}",
                        limit=limit,
                    )
                    if not allowed:
                        return JSONResponse(
                            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            content=build_error_payload(
                                detail="Too many requests. Please wait briefly before retrying.",
                                code="RATE_LIMIT_EXCEEDED",
                            ),
                            headers={
                                "Retry-After": str(retry_after),
                                "X-Request-ID": req_id,
                            },
                        )

            response = await call_next(request)

            # 3. Defensive HTTP security headers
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
        finally:
            _request_id_ctx.reset(token)
