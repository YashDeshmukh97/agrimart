import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import (
    Base,
    CreatedAtMixin,
    JSONBType,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)

if TYPE_CHECKING:
    from app.models.order import Order
    from app.models.user import User


class Payment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Payment transaction attempt and verified gateway settlement record."""

    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payments_amount_positive"),
        CheckConstraint("amount_paise > 0", name="ck_payments_amount_paise_positive"),
        CheckConstraint("currency IN ('INR')", name="ck_payments_currency"),
        CheckConstraint("provider IN ('razorpay')", name="ck_payments_provider"),
        CheckConstraint(
            "status IN ("
            "'created', 'pending', 'authorized', 'captured', 'failed', "
            "'cancelled', 'refund_pending', 'partially_refunded', 'refunded'"
            ")",
            name="ck_payments_status",
        ),
        Index(
            "uq_payments_single_primary_capture_per_order",
            "order_id",
            unique=True,
            postgresql_where=text("is_primary_capture = true"),
            sqlite_where=text("is_primary_capture = 1"),
        ),
        Index("ix_payments_order_status", "order_id", "status"),
        Index("ix_payments_buyer_created", "buyer_id", "created_at"),
        Index("ix_payments_gateway_order", "gateway_order_id"),
        Index("ix_payments_created_at", "created_at"),
    )

    payment_reference: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="RESTRICT"),
        nullable=False,
    )
    buyer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(30), nullable=False, default="razorpay")
    gateway_order_id: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    gateway_payment_id: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="created")
    is_primary_capture: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    needs_reconciliation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reconciliation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    payment_method: Mapped[str | None] = mapped_column(String(50), nullable=True)
    gateway_signature_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    gateway_response_ref: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    failure_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    order: Mapped["Order"] = relationship(back_populates="payments")
    buyer: Mapped["User"] = relationship(foreign_keys=[buyer_id])
    refunds: Mapped[list["PaymentRefund"]] = relationship(
        back_populates="payment", cascade="all, delete-orphan"
    )


class PaymentRefund(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Server-verified refund record linked to a captured payment."""

    __tablename__ = "payment_refunds"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payment_refunds_amount_positive"),
        CheckConstraint("amount_paise > 0", name="ck_payment_refunds_amount_paise_positive"),
        CheckConstraint("currency IN ('INR')", name="ck_payment_refunds_currency"),
        CheckConstraint("provider IN ('razorpay')", name="ck_payment_refunds_provider"),
        CheckConstraint(
            "status IN ('pending', 'processed', 'failed')",
            name="ck_payment_refunds_status",
        ),
        Index("ix_payment_refunds_payment_status", "payment_id", "status"),
        Index("ix_payment_refunds_order_created", "order_id", "created_at"),
    )

    refund_reference: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    payment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="RESTRICT"),
        nullable=False,
    )
    initiated_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(30), nullable=False, default="razorpay")
    gateway_refund_id: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    gateway_response_ref: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    payment: Mapped["Payment"] = relationship(back_populates="refunds")
    order: Mapped["Order"] = relationship(back_populates="refunds")
    initiated_by: Mapped["User"] = relationship(foreign_keys=[initiated_by_id])


class PaymentWebhookEvent(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Durable idempotent log of verified gateway webhook deliveries."""

    __tablename__ = "payment_webhook_events"
    __table_args__ = (
        UniqueConstraint("provider", "event_id", name="uq_webhook_provider_event_id"),
        CheckConstraint("provider IN ('razorpay')", name="ck_payment_webhook_provider"),
        CheckConstraint(
            "processing_status IN ('received', 'processed', 'ignored', 'failed', 'duplicate')",
            name="ck_payment_webhook_status",
        ),
        Index("ix_webhook_gateway_payment", "gateway_payment_id"),
        Index("ix_webhook_gateway_order", "gateway_order_id"),
    )

    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    event_id: Mapped[str] = mapped_column(String(120), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    gateway_order_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    gateway_payment_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    gateway_refund_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    signature_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    processing_status: Mapped[str] = mapped_column(String(30), nullable=False, default="received")
    outcome_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    sanitized_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
