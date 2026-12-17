from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

PaymentStatus = Literal[
    "created",
    "pending",
    "authorized",
    "captured",
    "failed",
    "cancelled",
    "refund_pending",
    "partially_refunded",
    "refunded",
]

RefundStatus = Literal["pending", "processed", "failed"]


class PaymentGatewayConfigResponse(BaseModel):
    provider: Literal["razorpay"]
    mode: Literal["test", "live"]
    currency: Literal["INR"]
    configured: bool
    webhook_configured: bool


class InitiatePaymentRequest(BaseModel):
    """Optional client idempotency key only; payable amount and currency are always derived server-side."""

    model_config = ConfigDict(extra="forbid")

    idempotency_key: str | None = Field(default=None, min_length=4, max_length=100)


class InitiatePaymentResponse(BaseModel):
    payment_id: UUID
    payment_reference: str
    order_id: UUID
    order_number: str
    provider: Literal["razorpay"]
    mode: Literal["test", "live"]
    gateway_key_id: str
    gateway_order_id: str
    amount: Decimal
    amount_paise: int
    currency: Literal["INR"]
    status: PaymentStatus
    buyer_name: str
    description: str


class VerifyPaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    razorpay_order_id: str = Field(min_length=4, max_length=100)
    razorpay_payment_id: str = Field(min_length=4, max_length=100)
    razorpay_signature: str = Field(min_length=16, max_length=256)


class TestCompletePaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gateway_order_id: str = Field(min_length=4, max_length=100)
    outcome: Literal["success", "failed"]
    payment_method: Literal["upi", "card", "netbanking"] = "upi"
    failure_reason: str | None = Field(default=None, max_length=500)


class RecordPaymentFailureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gateway_order_id: str = Field(min_length=4, max_length=100)
    gateway_payment_id: str | None = Field(default=None, max_length=100)
    error_code: str | None = Field(default=None, max_length=80)
    error_description: str | None = Field(default=None, max_length=500)


class CreateRefundRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Decimal | None = Field(default=None, gt=0)
    reason: str | None = Field(default=None, max_length=500)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=100)


class PaymentRefundResponse(BaseModel):
    id: UUID
    refund_reference: str
    payment_id: UUID
    order_id: UUID
    provider: Literal["razorpay"]
    gateway_refund_id: str | None = None
    amount: Decimal
    amount_paise: int
    currency: Literal["INR"]
    status: RefundStatus
    reason: str | None = None
    failure_reason: str | None = None
    processed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PaymentSummaryResponse(BaseModel):
    id: UUID
    payment_reference: str
    order_id: UUID
    order_number: str
    crop_name: str
    provider: Literal["razorpay"]
    gateway_order_id: str | None = None
    gateway_payment_id: str | None = None
    amount: Decimal
    amount_paise: int
    currency: Literal["INR"]
    status: PaymentStatus
    is_primary_capture: bool
    needs_reconciliation: bool
    reconciliation_reason: str | None = None
    payment_method: str | None = None
    gateway_signature_verified: bool
    failure_code: str | None = None
    failure_reason: str | None = None
    refunded_amount: Decimal = Decimal("0.00")
    pool_id: UUID | None = None
    is_group_order: bool = False
    farmer_allocated_amount: Decimal | None = None
    farmer_payout_status: str | None = None
    verified_at: datetime | None = None
    captured_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PaymentDetailResponse(PaymentSummaryResponse):
    gateway_summary: dict[str, Any] | None = None
    refunds: list[PaymentRefundResponse] = Field(default_factory=list)


class WebhookAckResponse(BaseModel):
    status: str
    event_id: str
    event_type: str
    processing_status: str
    message: str
