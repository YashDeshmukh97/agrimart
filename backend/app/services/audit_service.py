from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.security_middleware import get_request_id
from app.models.system import AdminAuditLog

SENSITIVE_KEY_FRAGMENTS = (
    "password",
    "secret",
    "token",
    "jwt",
    "api_key",
    "apikey",
    "authorization",
    "signature",
    "cvv",
    "card_number",
    "pan",
    "pin",
)


def sanitize_audit_metadata(value: Any, _depth: int = 0) -> Any:
    """Recursively scrub credentials, tokens, or secrets before persisting audit JSON."""
    if _depth > 5:
        return "[truncated]"
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            lowered = key_str.lower()
            if any(frag in lowered for frag in SENSITIVE_KEY_FRAGMENTS):
                cleaned[key_str] = "[redacted]"
            else:
                cleaned[key_str] = sanitize_audit_metadata(v, _depth + 1)
        return cleaned
    if isinstance(value, list):
        return [sanitize_audit_metadata(item, _depth + 1) for item in value[:50]]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def record_admin_audit(
    db: Session,
    *,
    admin_id: UUID,
    action: str,
    target_type: str,
    target_id: UUID,
    details: dict[str, Any] | None = None,
    outcome: str = "success",
) -> AdminAuditLog:
    """Append an audited administrative action record (never mutates existing audit rows)."""
    safe_outcome = outcome if outcome in ("success", "failure") else "success"
    entry = AdminAuditLog(
        admin_id=admin_id,
        action=action[:60],
        target_type=target_type[:40],
        target_id=target_id,
        request_id=get_request_id(),
        outcome=safe_outcome,
        details=sanitize_audit_metadata(details or {}),
    )
    db.add(entry)
    return entry
