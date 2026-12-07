import hashlib
import hmac
from typing import Any

from fastapi import status
import httpx

from app.core.config import Settings, settings
from app.core.exceptions import AppException
from app.core.logging import logger
from app.services.payment_providers.base import (
    GatewayOrderResult,
    GatewayPaymentResult,
    GatewayRefundResult,
    PaymentProvider,
)


def sanitize_gateway_payload(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Strip sensitive card/UPI/banking/contact fields before persistence or display."""
    if not isinstance(payload, dict):
        return {}

    allowed_keys = (
        "id",
        "entity",
        "amount",
        "amount_paid",
        "amount_due",
        "amount_refunded",
        "refund_status",
        "currency",
        "status",
        "receipt",
        "order_id",
        "payment_id",
        "method",
        "captured",
        "fee",
        "tax",
        "error_code",
        "error_description",
        "error_source",
        "error_step",
        "error_reason",
        "speed_processed",
        "created_at",
    )
    sanitized: dict[str, Any] = {
        key: payload[key] for key in allowed_keys if key in payload
    }

    acquirer = payload.get("acquirer_data")
    if isinstance(acquirer, dict):
        safe_acq = {
            k: acquirer[k]
            for k in ("rrn", "auth_code", "bank_transaction_id", "upi_transaction_id", "arn")
            if k in acquirer
        }
        if safe_acq:
            sanitized["acquirer_data"] = safe_acq

    return sanitized


class RazorpayPaymentProvider(PaymentProvider):
    """Official Razorpay REST API + HMAC-SHA256 implementation supporting Test & Live modes."""

    provider_name = "razorpay"

    def __init__(
        self,
        *,
        key_id: str,
        key_secret: str,
        webhook_secret: str,
        api_base_url: str = "https://api.razorpay.com/v1",
        timeout_seconds: float = 15.0,
        mode: str = "test",
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._key_id = key_id.strip()
        self._key_secret = key_secret.strip()
        self._webhook_secret = webhook_secret.strip()
        self._api_base_url = api_base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._mode = mode
        self._transport = transport

    @classmethod
    def from_settings(cls, cfg: Settings = settings) -> "RazorpayPaymentProvider":
        return cls(
            key_id=cfg.RAZORPAY_KEY_ID,
            key_secret=cfg.RAZORPAY_KEY_SECRET,
            webhook_secret=cfg.RAZORPAY_WEBHOOK_SECRET,
            api_base_url=cfg.RAZORPAY_API_BASE_URL,
            timeout_seconds=cfg.PAYMENT_HTTP_TIMEOUT_SECONDS,
            mode=cfg.PAYMENT_MODE,
        )

    def require_configured(self) -> None:
        if not self._key_id or not self._key_secret:
            raise AppException(
                detail=(
                    "Payment gateway credentials (RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET) "
                    "are not configured on the server."
                ),
                code="PAYMENT_GATEWAY_NOT_CONFIGURED",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

    def require_webhook_secret(self) -> None:
        if not self._webhook_secret:
            raise AppException(
                detail="Payment webhook secret (RAZORPAY_WEBHOOK_SECRET) is not configured.",
                code="PAYMENT_WEBHOOK_NOT_CONFIGURED",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

    def get_public_key_id(self) -> str:
        self.require_configured()
        return self._key_id

    def _client(self) -> httpx.Client:
        self.require_configured()
        kwargs: dict[str, Any] = {
            "base_url": self._api_base_url,
            "auth": (self._key_id, self._key_secret),
            "timeout": self._timeout_seconds,
            "headers": {"Accept": "application/json"},
        }
        if self._transport is not None:
            kwargs["transport"] = self._transport
        return httpx.Client(**kwargs)

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        try:
            with self._client() as client:
                response = client.request(method, path, json=json_body)
        except httpx.HTTPError as exc:
            logger.warning("Razorpay HTTP transport error on %s %s: %s", method, path, type(exc).__name__)
            raise AppException(
                detail="Unable to reach payment gateway right now. Please try again shortly.",
                code="PAYMENT_GATEWAY_UNREACHABLE",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc

        try:
            data = response.json()
        except ValueError:
            data = {}

        if response.status_code >= 400:
            err_obj = data.get("error") if isinstance(data, dict) else None
            err_desc = (
                err_obj.get("description")
                if isinstance(err_obj, dict) and err_obj.get("description")
                else f"Gateway rejected request with HTTP {response.status_code}."
            )
            logger.warning(
                "Razorpay API rejected %s %s (status=%s)",
                method,
                path,
                response.status_code,
            )
            raise AppException(
                detail=str(err_desc),
                code="PAYMENT_GATEWAY_ERROR",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        if not isinstance(data, dict):
            raise AppException(
                detail="Unexpected response structure from payment gateway.",
                code="PAYMENT_GATEWAY_ERROR",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        return data

    def create_order(
        self,
        *,
        amount_paise: int,
        currency: str,
        receipt: str,
        notes: dict[str, str] | None = None,
    ) -> GatewayOrderResult:
        payload: dict[str, Any] = {
            "amount": int(amount_paise),
            "currency": currency,
            "receipt": receipt[:40],
            "payment_capture": 1,
        }
        if notes:
            payload["notes"] = {k: str(v)[:200] for k, v in notes.items()}

        data = self._request("POST", "/orders", json_body=payload)
        gateway_order_id = str(data.get("id") or "").strip()
        if not gateway_order_id:
            raise AppException(
                detail="Payment gateway did not return an order identifier.",
                code="PAYMENT_GATEWAY_ERROR",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        return GatewayOrderResult(
            provider=self.provider_name,
            gateway_order_id=gateway_order_id,
            amount_paise=int(data.get("amount") or amount_paise),
            currency=str(data.get("currency") or currency),
            status=str(data.get("status") or "created"),
            sanitized_payload=sanitize_gateway_payload(data),
        )

    def fetch_payment(self, gateway_payment_id: str) -> GatewayPaymentResult:
        data = self._request("GET", f"/payments/{gateway_payment_id}")
        pid = str(data.get("id") or gateway_payment_id).strip()
        return GatewayPaymentResult(
            provider=self.provider_name,
            gateway_payment_id=pid,
            gateway_order_id=(str(data["order_id"]).strip() if data.get("order_id") else None),
            amount_paise=int(data.get("amount") or 0),
            currency=str(data.get("currency") or ""),
            status=str(data.get("status") or ""),
            payment_method=(str(data["method"]).strip() if data.get("method") else None),
            error_code=(str(data["error_code"]).strip() if data.get("error_code") else None),
            error_description=(
                str(data["error_description"]).strip()
                if data.get("error_description")
                else None
            ),
            sanitized_payload=sanitize_gateway_payload(data),
        )

    def verify_payment_signature(
        self,
        *,
        gateway_order_id: str,
        gateway_payment_id: str,
        signature: str,
    ) -> bool:
        self.require_configured()
        if not gateway_order_id or not gateway_payment_id or not signature:
            return False
        message = f"{gateway_order_id}|{gateway_payment_id}".encode("utf-8")
        expected = hmac.new(
            self._key_secret.encode("utf-8"),
            message,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature.strip())

    def verify_webhook_signature(
        self,
        *,
        raw_body: bytes,
        signature: str,
    ) -> bool:
        self.require_webhook_secret()
        if not raw_body or not signature:
            return False
        expected = hmac.new(
            self._webhook_secret.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature.strip())

    def create_refund(
        self,
        *,
        gateway_payment_id: str,
        amount_paise: int,
        receipt: str,
        notes: dict[str, str] | None = None,
    ) -> GatewayRefundResult:
        payload: dict[str, Any] = {
            "amount": int(amount_paise),
            "speed": "normal",
            "receipt": receipt[:40],
        }
        if notes:
            payload["notes"] = {k: str(v)[:200] for k, v in notes.items()}

        data = self._request("POST", f"/payments/{gateway_payment_id}/refund", json_body=payload)
        gateway_refund_id = str(data.get("id") or "").strip()
        if not gateway_refund_id:
            raise AppException(
                detail="Payment gateway did not return a refund identifier.",
                code="PAYMENT_GATEWAY_ERROR",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        return GatewayRefundResult(
            provider=self.provider_name,
            gateway_refund_id=gateway_refund_id,
            gateway_payment_id=str(data.get("payment_id") or gateway_payment_id),
            amount_paise=int(data.get("amount") or amount_paise),
            currency=str(data.get("currency") or "INR"),
            status=str(data.get("status") or "pending"),
            sanitized_payload=sanitize_gateway_payload(data),
        )

    def fetch_refund(
        self,
        *,
        gateway_payment_id: str,
        gateway_refund_id: str,
    ) -> GatewayRefundResult:
        data = self._request(
            "GET", f"/payments/{gateway_payment_id}/refunds/{gateway_refund_id}"
        )
        return GatewayRefundResult(
            provider=self.provider_name,
            gateway_refund_id=str(data.get("id") or gateway_refund_id),
            gateway_payment_id=str(data.get("payment_id") or gateway_payment_id),
            amount_paise=int(data.get("amount") or 0),
            currency=str(data.get("currency") or "INR"),
            status=str(data.get("status") or "pending"),
            sanitized_payload=sanitize_gateway_payload(data),
        )
