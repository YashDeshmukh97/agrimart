from collections import defaultdict
import threading
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rate_limiter import get_rate_limiter_backend
from app.models.logistics import Delivery
from app.models.payment import Payment


class _OperationalMetricsRegistry:
    """Thread-safe in-process HTTP and rate-limiter counters."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self.requests_total = 0
            self.errors_4xx_total = 0
            self.errors_5xx_total = 0
            self.duration_ms_sum = 0.0
            self.duration_ms_max = 0.0
            self.rate_limit_rejections_by_scope: dict[str, int] = defaultdict(int)
            self.rate_limit_backend_errors_total = 0

    def record_request(self, status_code: int, duration_ms: float) -> None:
        with self._lock:
            self.requests_total += 1
            if 400 <= status_code < 500:
                self.errors_4xx_total += 1
            elif status_code >= 500:
                self.errors_5xx_total += 1
            self.duration_ms_sum += duration_ms
            if duration_ms > self.duration_ms_max:
                self.duration_ms_max = duration_ms

    def record_rate_limit_rejection(self, scope: str) -> None:
        with self._lock:
            self.rate_limit_rejections_by_scope[scope] += 1

    def record_rate_limit_backend_error(self) -> None:
        with self._lock:
            self.rate_limit_backend_errors_total += 1

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            avg_ms = (
                round(self.duration_ms_sum / self.requests_total, 2)
                if self.requests_total > 0
                else 0.0
            )
            error_total = self.errors_4xx_total + self.errors_5xx_total
            error_rate = (
                round(error_total / self.requests_total, 4)
                if self.requests_total > 0
                else 0.0
            )
            return {
                "http_requests_total": self.requests_total,
                "http_errors_4xx_total": self.errors_4xx_total,
                "http_errors_5xx_total": self.errors_5xx_total,
                "http_error_rate": error_rate,
                "http_request_duration_avg_ms": avg_ms,
                "http_request_duration_max_ms": round(self.duration_ms_max, 2),
                "rate_limit_rejections_total": sum(
                    self.rate_limit_rejections_by_scope.values()
                ),
                "rate_limit_rejections_by_scope": dict(
                    self.rate_limit_rejections_by_scope
                ),
                "rate_limit_backend_errors_total": self.rate_limit_backend_errors_total,
            }


metrics_registry = _OperationalMetricsRegistry()


def check_redis_status() -> str:
    """Probe Redis if configured; returns 'connected', 'unavailable', or 'not_configured'."""
    if settings.resolved_rate_limit_backend != "redis":
        return "not_configured"
    backend = get_rate_limiter_backend()
    return "connected" if backend.ping() else "unavailable"


def get_operational_metrics(db: Session) -> dict[str, Any]:
    """Combine live process HTTP/rate-limit metrics with PostgreSQL/Redis readiness & failures."""
    snap = metrics_registry.snapshot()

    db_connected = True
    failed_payments = 0
    failed_deliveries = 0
    try:
        db.execute(text("SELECT 1"))
        failed_payments = int(
            db.scalar(
                select(func.count(Payment.id)).where(Payment.status == "failed")
            )
            or 0
        )
        failed_deliveries = int(
            db.scalar(
                select(func.count(Delivery.id)).where(Delivery.status == "failed")
            )
            or 0
        )
    except SQLAlchemyError:
        db_connected = False

    redis_status = check_redis_status()
    return {
        **snap,
        "database_connected": db_connected,
        "redis_status": redis_status,
        "rate_limit_backend": settings.resolved_rate_limit_backend,
        "payment_failures_total": failed_payments,
        "delivery_failures_total": failed_deliveries,
    }


def render_prometheus_metrics(metrics: dict[str, Any]) -> str:
    """Format operational metrics into Prometheus text exposition format."""
    lines = [
        "# HELP mandimitra_http_requests_total Total HTTP requests handled.",
        "# TYPE mandimitra_http_requests_total counter",
        f"mandimitra_http_requests_total {metrics['http_requests_total']}",
        "# HELP mandimitra_http_errors_4xx_total Total HTTP 4xx responses.",
        "# TYPE mandimitra_http_errors_4xx_total counter",
        f"mandimitra_http_errors_4xx_total {metrics['http_errors_4xx_total']}",
        "# HELP mandimitra_http_errors_5xx_total Total HTTP 5xx responses.",
        "# TYPE mandimitra_http_errors_5xx_total counter",
        f"mandimitra_http_errors_5xx_total {metrics['http_errors_5xx_total']}",
        "# HELP mandimitra_http_request_duration_avg_ms Average HTTP latency in milliseconds.",
        "# TYPE mandimitra_http_request_duration_avg_ms gauge",
        f"mandimitra_http_request_duration_avg_ms {metrics['http_request_duration_avg_ms']}",
        "# HELP mandimitra_rate_limit_rejections_total Total rate-limited requests.",
        "# TYPE mandimitra_rate_limit_rejections_total counter",
        f"mandimitra_rate_limit_rejections_total {metrics['rate_limit_rejections_total']}",
        "# HELP mandimitra_rate_limit_backend_errors_total Total rate-limit backend errors.",
        "# TYPE mandimitra_rate_limit_backend_errors_total counter",
        f"mandimitra_rate_limit_backend_errors_total {metrics['rate_limit_backend_errors_total']}",
        "# HELP mandimitra_database_connected Database connectivity (1=up, 0=down).",
        "# TYPE mandimitra_database_connected gauge",
        f"mandimitra_database_connected {1 if metrics['database_connected'] else 0}",
        "# HELP mandimitra_redis_connected Redis connectivity (1=up, 0=down/not_configured).",
        "# TYPE mandimitra_redis_connected gauge",
        f"mandimitra_redis_connected {1 if metrics['redis_status'] == 'connected' else 0}",
        "# HELP mandimitra_payment_failures_total Total failed payments persisted in PostgreSQL.",
        "# TYPE mandimitra_payment_failures_total gauge",
        f"mandimitra_payment_failures_total {metrics['payment_failures_total']}",
        "# HELP mandimitra_delivery_failures_total Total failed deliveries persisted in PostgreSQL.",
        "# TYPE mandimitra_delivery_failures_total gauge",
        f"mandimitra_delivery_failures_total {metrics['delivery_failures_total']}",
    ]
    return "\n".join(lines) + "\n"
