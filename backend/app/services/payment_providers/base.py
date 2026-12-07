from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class GatewayOrderResult:
    provider: str
    gateway_order_id: str
    amount_paise: int
    currency: str
    status: str
    sanitized_payload: dict[str, Any]


@dataclass(frozen=True)
class GatewayPaymentResult:
    provider: str
    gateway_payment_id: str
    gateway_order_id: str | None
    amount_paise: int
    currency: str
    status: str
    payment_method: str | None
    error_code: str | None
    error_description: str | None
    sanitized_payload: dict[str, Any]


@dataclass(frozen=True)
class GatewayRefundResult:
    provider: str
    gateway_refund_id: str
    gateway_payment_id: str
    amount_paise: int
    currency: str
    status: str
    sanitized_payload: dict[str, Any]


class PaymentProvider(ABC):
    """Abstract payment gateway interface separating domain logic from vendor APIs."""

    provider_name: str

    @abstractmethod
    def require_configured(self) -> None:
        """Raise 503 AppException if gateway API credentials are missing."""

    @abstractmethod
    def require_webhook_secret(self) -> None:
        """Raise 503 AppException if webhook verification secret is missing."""

    @abstractmethod
    def get_public_key_id(self) -> str:
        """Return safe client-facing publishable key identifier (never key_secret)."""

    @abstractmethod
    def create_order(
        self,
        *,
        amount_paise: int,
        currency: str,
        receipt: str,
        notes: dict[str, str] | None = None,
    ) -> GatewayOrderResult:
        """Create a server-side gateway payment order."""

    @abstractmethod
    def fetch_payment(self, gateway_payment_id: str) -> GatewayPaymentResult:
        """Fetch authoritative payment state directly from the gateway."""

    @abstractmethod
    def verify_payment_signature(
        self,
        *,
        gateway_order_id: str,
        gateway_payment_id: str,
        signature: str,
    ) -> bool:
        """Verify checkout callback cryptographic signature."""

    @abstractmethod
    def verify_webhook_signature(
        self,
        *,
        raw_body: bytes,
        signature: str,
    ) -> bool:
        """Verify raw webhook payload HMAC signature."""

    @abstractmethod
    def create_refund(
        self,
        *,
        gateway_payment_id: str,
        amount_paise: int,
        receipt: str,
        notes: dict[str, str] | None = None,
    ) -> GatewayRefundResult:
        """Create a full or partial refund on a captured payment."""

    @abstractmethod
    def fetch_refund(
        self,
        *,
        gateway_payment_id: str,
        gateway_refund_id: str,
    ) -> GatewayRefundResult:
        """Fetch authoritative refund state from the gateway."""
