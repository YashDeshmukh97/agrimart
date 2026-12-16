from datetime import datetime, timezone
import json
import logging
import re
import sys

from app.core.config import settings

_SENSITIVE_URL_CREDS_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.\-]*://)([^:@/\s]+):([^@/\s]+)@")
_BEARER_TOKEN_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9\-_.=]+", re.IGNORECASE)
_SECRET_KV_RE = re.compile(
    r"((?:password|secret|token|api[-_]?key|signature|razorpay_key_secret|gemini_api_key|data_gov_api_key)\s*[=:]\s*)([^\s,;'\"]+)",
    re.IGNORECASE,
)
_GOOGLE_API_KEY_RE = re.compile(r"AIza[0-9A-Za-z\-_]{20,}")


def sanitize_log_text(message: str) -> str:
    """Scrub credentials, bearer tokens, API keys, and URL passwords from log lines."""
    cleaned = _SENSITIVE_URL_CREDS_RE.sub(r"\1[redacted]:[redacted]@", message)
    cleaned = _BEARER_TOKEN_RE.sub(r"\1[redacted]", cleaned)
    cleaned = _SECRET_KV_RE.sub(r"\1[redacted]", cleaned)
    cleaned = _GOOGLE_API_KEY_RE.sub("[redacted-google-key]", cleaned)
    return cleaned


class StructuredJsonFormatter(logging.Formatter):
    """Emit structured single-line JSON logs for container stdout/stderr aggregation."""

    _STRUCTURED_ATTRS = (
        "request_id",
        "method",
        "route",
        "status_code",
        "duration_ms",
        "error_code",
    )

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": sanitize_log_text(record.getMessage()),
        }
        for attr in self._STRUCTURED_ATTRS:
            val = getattr(record, attr, None)
            if val is not None:
                payload[attr] = val
        if record.exc_info:
            payload["exception_type"] = record.exc_info[0].__name__ if record.exc_info[0] else "Error"
        return json.dumps(payload, separators=(",", ":"), default=str)


class SanitizingTextFormatter(logging.Formatter):
    """Human-readable stdout formatter that also scrubs sensitive fragments."""

    def format(self, record: logging.LogRecord) -> str:
        formatted = super().format(record)
        return sanitize_log_text(formatted)


def configure_logging() -> logging.Logger:
    """Configure centralized application logging (text in dev, JSON in staging/prod)."""
    level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    if settings.LOG_FORMAT == "json":
        handler.setFormatter(StructuredJsonFormatter())
    else:
        handler.setFormatter(
            SanitizingTextFormatter(
                fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )

    logging.basicConfig(level=level, handlers=[handler], force=True)
    app_logger = logging.getLogger("agrimart")
    app_logger.setLevel(level)
    return app_logger


logger = configure_logging()
