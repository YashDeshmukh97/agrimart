from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import math
import threading
from typing import Any
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import settings
from app.core.exceptions import AppException
from app.core.logging import logger
from app.db.base import utc_now
from app.models.order import Order, OrderHistory
from app.models.payment import Payment, PaymentRefund, PaymentWebhookEvent
from app.models.pool import GroupOrderAllocation, GroupPool
from app.models.system import Notification
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.payment import (
    CreateRefundRequest,
    InitiatePaymentRequest,
    InitiatePaymentResponse,
    PaymentDetailResponse,
    PaymentGatewayConfigResponse,
    PaymentRefundResponse,
    PaymentSummaryResponse,
    RecordPaymentFailureRequest,
    TestCompletePaymentRequest,
    VerifyPaymentRequest,
    WebhookAckResponse,
)
from app.services import notification_service
from app.services.payment_providers import PaymentProvider, RazorpayPaymentProvider
from app.services.payment_providers.razorpay_provider import sanitize_gateway_payload

SUPPORTED_WEBHOOK_EVENTS = {
    "payment.authorized",
    "payment.captured",
    "payment.failed",
    "refund.processed",
    "refund.failed",
}

CAPTURED_LIKE_STATUSES = {"captured", "refund_pending", "partially_refunded", "refunded"}
ACTIVE_UNPAID_ATTEMPT_STATUSES = {"created", "pending"}
_sqlite_ref_lock = threading.Lock()


def to_paise(amount: Decimal) -> int:
    """Convert INR Decimal amount into integer paise using exact Decimal arithmetic."""
    quantized = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    paise = int((quantized * Decimal("100")).to_integral_value())
    if paise <= 0:
        raise AppException(
            detail="Payment amount must be greater than zero.",
            code="INVALID_PAYMENT_AMOUNT",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return paise


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _next_sequence_reference(
    db: Session,
    *,
    seq_name: str,
    model_cls: type[Payment] | type[PaymentRefund],
    col_attr: Any,
    prefix: str,
) -> str:
    year = utc_now().year
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        seq_val = db.execute(text(f"SELECT nextval('{seq_name}')")).scalar_one()
        return f"{prefix}-{year}-{int(seq_val):06d}"

    with _sqlite_ref_lock:
        existing_count = db.scalar(
            select(func.count(model_cls.id)).where(col_attr.like(f"{prefix}-{year}-%"))
        )
        candidate = int(existing_count or 0) + 1
        while (
            db.scalar(
                select(model_cls.id).where(col_attr == f"{prefix}-{year}-{candidate:06d}")
            )
            is not None
        ):
            candidate += 1
        return f"{prefix}-{year}-{candidate:06d}"


def _create_notification_once(
    db: Session,
    *,
    user_id: UUID,
    notif_type: str,
    title: str,
    message: str,
    reference_type: str,
    reference_id: UUID,
) -> None:
    existing_id = db.scalar(
        select(Notification.id).where(
            Notification.user_id == user_id,
            Notification.type == notif_type,
            Notification.reference_type == reference_type,
            Notification.reference_id == reference_id,
        )
    )
    if existing_id is not None:
        return
    notification_service.create_notification(
        db,
        user_id=user_id,
        notif_type=notif_type,
        title=title,
        message=message,
        reference_type=reference_type,
        reference_id=reference_id,
    )


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _lock_order_and_payments(db: Session, order_id: UUID) -> tuple[Order, list[Payment]]:
    """Lock Order first, then its Payment rows in consistent order to prevent deadlocks."""
    order = db.scalar(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if order is None:
        raise AppException(
            detail="Order not found.",
            code="ORDER_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    payments = (
        db.scalars(
            select(Payment)
            .where(Payment.order_id == order.id)
            .order_by(Payment.created_at.asc(), Payment.id.asc())
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        .all()
    )
    return order, list(payments)


def _lock_refunds_for_payment(db: Session, payment_id: UUID) -> list[PaymentRefund]:
    return list(
        db.scalars(
            select(PaymentRefund)
            .where(PaymentRefund.payment_id == payment_id)
            .order_by(PaymentRefund.created_at.asc(), PaymentRefund.id.asc())
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()
    )


def _sum_refunded_amounts(refunds: list[PaymentRefund]) -> tuple[Decimal, Decimal]:
    """Return (processed_amount, reserved_or_processed_amount)."""
    processed = Decimal("0.00")
    committed = Decimal("0.00")
    for refund in refunds:
        if refund.status == "processed":
            processed += refund.amount
            committed += refund.amount
        elif refund.status == "pending":
            committed += refund.amount
    return processed.quantize(Decimal("0.01")), committed.quantize(Decimal("0.01"))


def _to_refund_response(refund: PaymentRefund) -> PaymentRefundResponse:
    return PaymentRefundResponse(
        id=refund.id,
        refund_reference=refund.refund_reference,
        payment_id=refund.payment_id,
        order_id=refund.order_id,
        provider=refund.provider,  # type: ignore[arg-type]
        gateway_refund_id=refund.gateway_refund_id,
        amount=refund.amount,
        amount_paise=refund.amount_paise,
        currency=refund.currency,  # type: ignore[arg-type]
        status=refund.status,  # type: ignore[arg-type]
        reason=refund.reason,
        failure_reason=refund.failure_reason,
        processed_at=refund.processed_at,
        created_at=refund.created_at,
        updated_at=refund.updated_at,
    )


def _to_payment_summary(
    payment: Payment,
    *,
    viewer_farmer_id: UUID | None = None,
) -> PaymentSummaryResponse:
    refunds = list(payment.refunds or [])
    processed_refund, _ = _sum_refunded_amounts(refunds)
    order = payment.order
    pool_id = order.pool_id if order is not None else None
    is_group = pool_id is not None
    farmer_alloc_amt = None
    farmer_payout_stat = None
    if viewer_farmer_id is not None and order is not None and is_group:
        alloc = next(
            (a for a in (order.allocations or []) if a.farmer_id == viewer_farmer_id),
            None,
        )
        if alloc is not None:
            farmer_alloc_amt = alloc.allocated_amount
            farmer_payout_stat = alloc.payout_status

    return PaymentSummaryResponse(
        id=payment.id,
        payment_reference=payment.payment_reference,
        order_id=payment.order_id,
        order_number=order.order_number if order else "",
        crop_name=order.crop_name if order else "",
        provider=payment.provider,  # type: ignore[arg-type]
        gateway_order_id=payment.gateway_order_id,
        gateway_payment_id=payment.gateway_payment_id,
        amount=payment.amount,
        amount_paise=payment.amount_paise,
        currency=payment.currency,  # type: ignore[arg-type]
        status=payment.status,  # type: ignore[arg-type]
        is_primary_capture=payment.is_primary_capture,
        needs_reconciliation=payment.needs_reconciliation,
        reconciliation_reason=payment.reconciliation_reason,
        payment_method=payment.payment_method,
        gateway_signature_verified=payment.gateway_signature_verified,
        failure_code=payment.failure_code,
        failure_reason=payment.failure_reason,
        refunded_amount=processed_refund,
        pool_id=pool_id,
        is_group_order=is_group,
        farmer_allocated_amount=farmer_alloc_amt,
        farmer_payout_status=farmer_payout_stat,
        verified_at=payment.verified_at,
        captured_at=payment.captured_at,
        created_at=payment.created_at,
        updated_at=payment.updated_at,
    )


def _to_payment_detail(
    payment: Payment,
    *,
    viewer_farmer_id: UUID | None = None,
) -> PaymentDetailResponse:
    summary = _to_payment_summary(payment, viewer_farmer_id=viewer_farmer_id)
    ordered_refunds = sorted(
        list(payment.refunds or []),
        key=lambda r: (_as_utc(r.created_at), str(r.id)),
    )
    return PaymentDetailResponse(
        **summary.model_dump(),
        gateway_summary=payment.gateway_response_ref,
        refunds=[_to_refund_response(r) for r in ordered_refunds],
    )


def _load_hydrated_payment_or_404(db: Session, payment_id: UUID) -> Payment:
    payment = db.scalar(
        select(Payment)
        .options(
            joinedload(Payment.order).joinedload(Order.allocations),
            joinedload(Payment.order).joinedload(Order.pool),
            joinedload(Payment.refunds),
        )
        .where(Payment.id == payment_id)
    )
    if payment is None:
        raise AppException(
            detail="Payment record not found.",
            code="PAYMENT_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return payment


def get_gateway_config() -> PaymentGatewayConfigResponse:
    return PaymentGatewayConfigResponse(
        provider=settings.PAYMENT_PROVIDER,
        mode=settings.PAYMENT_MODE,
        currency=settings.PAYMENT_CURRENCY,
        configured=settings.is_payment_gateway_configured,
        webhook_configured=settings.is_payment_webhook_configured,
    )


def _apply_verified_capture(
    db: Session,
    *,
    order: Order,
    all_order_payments: list[Payment],
    payment: Payment,
    gateway_payment_id: str,
    gateway_order_id: str | None,
    payment_method: str | None,
    sanitized_payload: dict[str, Any],
    signature_verified: bool,
    actor_user: User | None,
    actor_role: str,
    source_label: str,
) -> bool:
    """
    Transition a verified captured payment transactionally under `order -> payments` locks.

    Returns True if a new capture transition occurred, False if already captured (idempotent).
    """
    existing_with_pid = next(
        (
            p
            for p in all_order_payments
            if p.gateway_payment_id == gateway_payment_id and p.id != payment.id
        ),
        None,
    )
    if existing_with_pid is not None:
        return False

    if payment.status in CAPTURED_LIKE_STATUSES:
        return False

    other_primary = next(
        (p for p in all_order_payments if p.is_primary_capture and p.id != payment.id),
        None,
    )
    now = utc_now()
    payment.gateway_payment_id = gateway_payment_id
    if gateway_order_id and not payment.gateway_order_id:
        payment.gateway_order_id = gateway_order_id
    if payment_method:
        payment.payment_method = payment_method
    payment.gateway_response_ref = sanitized_payload
    payment.gateway_signature_verified = payment.gateway_signature_verified or signature_verified
    payment.verified_at = now
    payment.captured_at = now
    payment.failure_code = None
    payment.failure_reason = None
    payment.status = "captured"

    is_cancelled_order = order.status == "cancelled"
    is_duplicate_capture = other_primary is not None

    if is_cancelled_order or is_duplicate_capture:
        payment.is_primary_capture = False
        payment.needs_reconciliation = True
        if is_cancelled_order:
            payment.reconciliation_reason = (
                "Payment captured after order was already cancelled; refund or reconciliation required."
            )
            history_note = (
                f"Late payment capture {payment.payment_reference} detected on cancelled order; "
                "order stayed cancelled and flagged for refund/reconciliation."
            )
            notif_title = f"Action required: late payment on cancelled order {order.order_number}"
            notif_msg = (
                f"Payment {payment.payment_reference} (₹{payment.amount}) was captured after "
                f"order {order.order_number} had already been cancelled. Refund processing is required."
            )
        else:
            payment.reconciliation_reason = (
                f"Duplicate capture alongside primary payment {other_primary.payment_reference}; "
                "refund or reconciliation required."
            )
            history_note = (
                f"Duplicate payment capture {payment.payment_reference} flagged for reconciliation."
            )
            notif_title = f"Duplicate payment detected on order {order.order_number}"
            notif_msg = (
                f"Additional payment {payment.payment_reference} (₹{payment.amount}) was captured "
                f"on already-paid order {order.order_number} and flagged for refund/reconciliation."
            )

        if order.payment_status not in ("refund_pending", "refunded", "partially_refunded"):
            order.payment_status = "reconciliation_required"

        db.add(payment)
        db.add(order)
        db.add(
            OrderHistory(
                order_id=order.id,
                actor_id=actor_user.id if actor_user is not None else order.buyer_id,
                actor_role=actor_role if actor_user is not None else "admin",
                previous_status=order.status,
                new_status=order.status,
                action="payment_reconciliation_required",
                note=history_note,
            )
        )
        _create_notification_once(
            db,
            user_id=order.buyer_id,
            notif_type="payment_reconciliation",
            title=notif_title,
            message=notif_msg,
            reference_type="payment",
            reference_id=payment.id,
        )
        return True

    # Normal primary capture
    payment.is_primary_capture = True
    payment.needs_reconciliation = False
    order.payment_status = "paid"
    db.add(payment)
    db.add(order)
    db.add(
        OrderHistory(
            order_id=order.id,
            actor_id=actor_user.id if actor_user is not None else order.buyer_id,
            actor_role=actor_role if actor_user is not None else "buyer",
            previous_status=order.status,
            new_status=order.status,
            action="payment_captured",
            note=(
                f"Payment {payment.payment_reference} verified via {source_label} "
                f"(₹{payment.amount} {payment.currency})."
            ),
        )
    )

    _create_notification_once(
        db,
        user_id=order.buyer_id,
        notif_type="payment_captured",
        title=f"Payment confirmed for {order.order_number}",
        message=(
            f"Payment {payment.payment_reference} of ₹{payment.amount} for {order.crop_name} "
            "has been verified and captured."
        ),
        reference_type="payment",
        reference_id=payment.id,
    )
    if order.farmer_id is not None:
        _create_notification_once(
            db,
            user_id=order.farmer_id,
            notif_type="payment_captured",
            title=f"Payment received for {order.order_number}",
            message=(
                f"Buyer completed verified payment of ₹{payment.amount} for "
                f"order {order.order_number} ({order.crop_name})."
            ),
            reference_type="order",
            reference_id=order.id,
        )
    elif order.pool_id is not None:
        allocations = list(
            db.scalars(
                select(GroupOrderAllocation)
                .where(GroupOrderAllocation.order_id == order.id)
                .order_by(GroupOrderAllocation.id.asc())
                .with_for_update()
                .execution_options(populate_existing=True)
            ).all()
        )
        for alloc in allocations:
            if alloc.payout_status == "pending_settlement":
                alloc.payout_status = "ready_for_manual_payout"
                db.add(alloc)
            _create_notification_once(
                db,
                user_id=alloc.farmer_id,
                notif_type="payment_captured",
                title=f"Buyer payment captured for {order.order_number}",
                message=(
                    f"Buyer payment verified on collective order {order.order_number}. "
                    f"Your pro-rata allocation of ₹{alloc.allocated_amount} is ready for manual settlement."
                ),
                reference_type="order",
                reference_id=order.id,
            )
    return True


def _recompute_payment_and_order_refund_state(
    db: Session,
    *,
    order: Order,
    payment: Payment,
    refunds: list[PaymentRefund],
) -> None:
    """Recompute Payment and Order statuses consistently from persisted Refund rows."""
    processed_amt, committed_amt = _sum_refunded_amounts(refunds)
    has_pending = any(r.status == "pending" for r in refunds)

    if processed_amt >= payment.amount:
        payment.status = "refunded"
    elif has_pending:
        payment.status = "refund_pending"
    elif processed_amt > Decimal("0.00"):
        payment.status = "partially_refunded"
    else:
        payment.status = "captured"

    db.add(payment)

    # Only sync Order.payment_status from the primary capture (or reconciliation order with no other refunds)
    if payment.is_primary_capture:
        if payment.status == "refunded":
            order.payment_status = "refunded"
        elif payment.status == "refund_pending":
            order.payment_status = "refund_pending"
        elif payment.status == "partially_refunded":
            order.payment_status = "partially_refunded"
        elif order.status == "cancelled" and committed_amt == Decimal("0.00"):
            order.payment_status = "refund_pending"
        else:
            order.payment_status = "paid"
        db.add(order)
        if order.pool_id is not None and order.payment_status in ("refunded", "partially_refunded", "refund_pending"):
            for alloc in db.scalars(
                select(GroupOrderAllocation).where(GroupOrderAllocation.order_id == order.id)
            ).all():
                if alloc.payout_status == "ready_for_manual_payout":
                    alloc.payout_status = "pending_settlement"
                    db.add(alloc)


def initiate_order_payment(
    db: Session,
    *,
    buyer: User,
    order_id: UUID,
    provider: PaymentProvider,
    payload: InitiatePaymentRequest | None = None,
    header_idempotency_key: str | None = None,
) -> InitiatePaymentResponse:
    order, existing_payments = _lock_order_and_payments(db, order_id)

    if order.buyer_id != buyer.id:
        raise AppException(
            detail="You do not have permission to initiate payment for another buyer's order.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if order.status == "cancelled":
        raise AppException(
            detail="Cancelled orders cannot accept new payments.",
            code="ORDER_CANCELLED",
            status_code=status.HTTP_409_CONFLICT,
        )

    if order.status == "completed":
        raise AppException(
            detail="Completed orders cannot initiate a new payment checkout.",
            code="ORDER_ALREADY_COMPLETED",
            status_code=status.HTTP_409_CONFLICT,
        )

    primary_capture = next((p for p in existing_payments if p.is_primary_capture), None)
    if primary_capture is not None or order.payment_status in (
        "paid",
        "refund_pending",
        "partially_refunded",
        "refunded",
    ):
        raise AppException(
            detail="This order has already been paid.",
            code="ORDER_ALREADY_PAID",
            status_code=status.HTTP_409_CONFLICT,
        )

    idem_key = _clean_text(
        (payload.idempotency_key if payload else None) or header_idempotency_key
    )
    if idem_key is not None:
        idem_match = db.scalar(
            select(Payment).where(Payment.idempotency_key == idem_key)
        )
        if idem_match is not None:
            if idem_match.order_id != order.id or idem_match.buyer_id != buyer.id:
                raise AppException(
                    detail="Idempotency key already belongs to another payment.",
                    code="IDEMPOTENCY_KEY_CONFLICT",
                    status_code=status.HTTP_409_CONFLICT,
                )
            if idem_match.status in ACTIVE_UNPAID_ATTEMPT_STATUSES and idem_match.gateway_order_id:
                provider.require_configured()
                return InitiatePaymentResponse(
                    payment_id=idem_match.id,
                    payment_reference=idem_match.payment_reference,
                    order_id=order.id,
                    order_number=order.order_number,
                    provider=idem_match.provider,  # type: ignore[arg-type]
                    mode=settings.PAYMENT_MODE,
                    gateway_key_id=provider.get_public_key_id(),
                    gateway_order_id=idem_match.gateway_order_id,
                    amount=idem_match.amount,
                    amount_paise=idem_match.amount_paise,
                    currency=idem_match.currency,  # type: ignore[arg-type]
                    status=idem_match.status,  # type: ignore[arg-type]
                    buyer_name=buyer.full_name,
                    description=f"Agrimart Order {order.order_number} ({order.crop_name})",
                )

    currency = settings.PAYMENT_CURRENCY
    if currency != "INR":
        raise AppException(
            detail=f"Unsupported payment currency '{currency}'.",
            code="UNSUPPORTED_CURRENCY",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    expected_amount = order.total_amount.quantize(Decimal("0.01"))
    expected_paise = to_paise(expected_amount)

    # Validate gateway credentials BEFORE modifying or returning any checkout configuration
    provider.require_configured()

    # Reuse active unpaid attempt for same order/amount to avoid duplicate gateway orders on retries
    reusable_attempt = next(
        (
            p
            for p in reversed(existing_payments)
            if p.status in ACTIVE_UNPAID_ATTEMPT_STATUSES
            and p.gateway_order_id
            and p.amount_paise == expected_paise
            and p.currency == currency
        ),
        None,
    )
    if reusable_attempt is not None:
        return InitiatePaymentResponse(
            payment_id=reusable_attempt.id,
            payment_reference=reusable_attempt.payment_reference,
            order_id=order.id,
            order_number=order.order_number,
            provider=reusable_attempt.provider,  # type: ignore[arg-type]
            mode=settings.PAYMENT_MODE,
            gateway_key_id=provider.get_public_key_id(),
            gateway_order_id=reusable_attempt.gateway_order_id or "",
            amount=reusable_attempt.amount,
            amount_paise=reusable_attempt.amount_paise,
            currency=reusable_attempt.currency,  # type: ignore[arg-type]
            status=reusable_attempt.status,  # type: ignore[arg-type]
            buyer_name=buyer.full_name,
            description=f"Agrimart Order {order.order_number} ({order.crop_name})",
        )

    payment_ref = _next_sequence_reference(
        db,
        seq_name="payment_reference_seq",
        model_cls=Payment,
        col_attr=Payment.payment_reference,
        prefix="PAY",
    )

    gateway_order = provider.create_order(
        amount_paise=expected_paise,
        currency=currency,
        receipt=payment_ref,
        notes={
            "order_id": str(order.id),
            "order_number": order.order_number,
            "payment_reference": payment_ref,
        },
    )

    payment = Payment(
        payment_reference=payment_ref,
        order_id=order.id,
        buyer_id=buyer.id,
        provider=provider.provider_name,
        gateway_order_id=gateway_order.gateway_order_id,
        amount=expected_amount,
        amount_paise=expected_paise,
        currency=currency,
        status="created",
        is_primary_capture=False,
        needs_reconciliation=False,
        gateway_signature_verified=False,
        gateway_response_ref=gateway_order.sanitized_payload,
        idempotency_key=idem_key,
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)

    return InitiatePaymentResponse(
        payment_id=payment.id,
        payment_reference=payment.payment_reference,
        order_id=order.id,
        order_number=order.order_number,
        provider=payment.provider,  # type: ignore[arg-type]
        mode=settings.PAYMENT_MODE,
        gateway_key_id=provider.get_public_key_id(),
        gateway_order_id=payment.gateway_order_id or "",
        amount=payment.amount,
        amount_paise=payment.amount_paise,
        currency=payment.currency,  # type: ignore[arg-type]
        status=payment.status,  # type: ignore[arg-type]
        buyer_name=buyer.full_name,
        description=f"Agrimart Order {order.order_number} ({order.crop_name})",
    )


def verify_order_payment(
    db: Session,
    *,
    buyer: User,
    provider: PaymentProvider,
    payload: VerifyPaymentRequest,
) -> PaymentDetailResponse:
    provider.require_configured()

    payment_lookup = db.scalar(
        select(Payment).where(Payment.gateway_order_id == payload.razorpay_order_id.strip())
    )
    if payment_lookup is None:
        raise AppException(
            detail="No matching payment attempt found for gateway order ID.",
            code="PAYMENT_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    order, order_payments = _lock_order_and_payments(db, payment_lookup.order_id)
    payment = next(p for p in order_payments if p.id == payment_lookup.id)

    if payment.buyer_id != buyer.id or order.buyer_id != buyer.id:
        raise AppException(
            detail="You do not have permission to verify another buyer's payment.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    # Idempotent short-circuit if already verified and captured
    if payment.status in CAPTURED_LIKE_STATUSES and payment.gateway_payment_id == payload.razorpay_payment_id.strip():
        return _to_payment_detail(_load_hydrated_payment_or_404(db, payment.id))
    # 1. Verify HMAC-SHA256 checkout signature
    sig_valid = provider.verify_payment_signature(
        gateway_order_id=payload.razorpay_order_id.strip(),
        gateway_payment_id=payload.razorpay_payment_id.strip(),
        signature=payload.razorpay_signature.strip(),
    )
    if not sig_valid:
        payment.status = "failed"
        payment.failure_code = "INVALID_SIGNATURE"
        payment.failure_reason = "Gateway signature verification failed."
        payment.gateway_signature_verified = False
        if order.payment_status == "pending":
            order.payment_status = "failed"
        db.add(payment)
        db.add(order)
        db.commit()
        raise AppException(
            detail="Payment verification failed: invalid gateway signature.",
            code="PAYMENT_VERIFICATION_FAILED",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    # 2. Fetch authoritative payment details from Razorpay API
    gw_payment = provider.fetch_payment(payload.razorpay_payment_id.strip())

    if gw_payment.gateway_order_id != payment.gateway_order_id:
        payment.status = "failed"
        payment.failure_code = "ORDER_MISMATCH"
        payment.failure_reason = "Gateway payment does not belong to the initiated gateway order."
        if order.payment_status == "pending":
            order.payment_status = "failed"
        db.add(payment)
        db.add(order)
        db.commit()
        raise AppException(
            detail="Payment verification failed: gateway order mismatch.",
            code="PAYMENT_ORDER_MISMATCH",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if gw_payment.currency != payment.currency:
        payment.status = "failed"
        payment.failure_code = "CURRENCY_MISMATCH"
        payment.failure_reason = (
            f"Expected currency '{payment.currency}' but gateway reported '{gw_payment.currency}'."
        )
        if order.payment_status == "pending":
            order.payment_status = "failed"
        db.add(payment)
        db.add(order)
        db.commit()
        raise AppException(
            detail="Payment verification failed: currency mismatch.",
            code="PAYMENT_CURRENCY_MISMATCH",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if gw_payment.amount_paise != payment.amount_paise:
        payment.status = "failed"
        payment.failure_code = "AMOUNT_MISMATCH"
        payment.failure_reason = (
            f"Expected {payment.amount_paise} paise but gateway reported {gw_payment.amount_paise} paise."
        )
        if order.payment_status == "pending":
            order.payment_status = "failed"
        db.add(payment)
        db.add(order)
        db.commit()
        raise AppException(
            detail="Payment verification failed: amount mismatch.",
            code="PAYMENT_AMOUNT_MISMATCH",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if gw_payment.status == "authorized":
        payment.gateway_payment_id = gw_payment.gateway_payment_id
        payment.payment_method = gw_payment.payment_method
        payment.gateway_signature_verified = True
        payment.status = "authorized"
        payment.gateway_response_ref = gw_payment.sanitized_payload
        db.add(payment)
        db.commit()
        raise AppException(
            detail="Payment is authorized but not yet captured by the gateway.",
            code="PAYMENT_NOT_CAPTURED",
            status_code=status.HTTP_409_CONFLICT,
        )

    if gw_payment.status != "captured":
        payment.gateway_payment_id = gw_payment.gateway_payment_id
        payment.payment_method = gw_payment.payment_method
        payment.status = "failed"
        payment.failure_code = gw_payment.error_code or "GATEWAY_NOT_CAPTURED"
        payment.failure_reason = (
            gw_payment.error_description
            or f"Gateway reported payment status '{gw_payment.status}' instead of 'captured'."
        )
        payment.gateway_response_ref = gw_payment.sanitized_payload
        if order.payment_status == "pending":
            order.payment_status = "failed"
        db.add(payment)
        db.add(order)
        _create_notification_once(
            db,
            user_id=order.buyer_id,
            notif_type="payment_failed",
            title=f"Payment failed for {order.order_number}",
            message=payment.failure_reason,
            reference_type="payment",
            reference_id=payment.id,
        )
        db.commit()
        raise AppException(
            detail=f"Payment was not captured (gateway status: '{gw_payment.status}').",
            code="PAYMENT_NOT_CAPTURED",
            status_code=status.HTTP_409_CONFLICT,
        )

    # 3. Valid captured payment -> record cleanly under lock
    _apply_verified_capture(
        db,
        order=order,
        all_order_payments=order_payments,
        payment=payment,
        gateway_payment_id=gw_payment.gateway_payment_id,
        gateway_order_id=gw_payment.gateway_order_id,
        payment_method=gw_payment.payment_method,
        sanitized_payload=gw_payment.sanitized_payload,
        signature_verified=True,
        actor_user=buyer,
        actor_role="buyer",
        source_label="server verification",
    )

    db.commit()
    return _to_payment_detail(_load_hydrated_payment_or_404(db, payment.id))

def record_payment_failure(
    db: Session,
    *,
    buyer: User,
    payload: RecordPaymentFailureRequest,
) -> PaymentDetailResponse:
    payment_lookup = db.scalar(
        select(Payment).where(Payment.gateway_order_id == payload.gateway_order_id.strip())
    )
    if payment_lookup is None:
        raise AppException(
            detail="Payment attempt not found.",
            code="PAYMENT_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    order, order_payments = _lock_order_and_payments(db, payment_lookup.order_id)
    payment = next(p for p in order_payments if p.id == payment_lookup.id)
    if payment.buyer_id != buyer.id:
        raise AppException(
            detail="You do not have permission to update another buyer's payment.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if payment.status in ACTIVE_UNPAID_ATTEMPT_STATUSES:
        payment.status = "failed"
        if payload.gateway_payment_id and not payment.gateway_payment_id:
            payment.gateway_payment_id = payload.gateway_payment_id.strip()
        payment.failure_code = _clean_text(payload.error_code) or "CHECKOUT_FAILED"
        payment.failure_reason = (
            _clean_text(payload.error_description)
            or "Payment was cancelled or failed during checkout."
        )
        if not any(p.is_primary_capture for p in order_payments) and order.payment_status in (
            "pending",
            "failed",
        ):
            order.payment_status = "failed"
            db.add(order)
        db.add(payment)
        _create_notification_once(
            db,
            user_id=buyer.id,
            notif_type="payment_failed",
            title=f"Payment failed for {order.order_number}",
            message=payment.failure_reason,
            reference_type="payment",
            reference_id=payment.id,
        )
        db.commit()

    return _to_payment_detail(_load_hydrated_payment_or_404(db, payment.id))


def _require_test_payment_mode() -> None:
    if settings.PAYMENT_MODE != "test" or settings.PAYMENT_ALLOW_LIVE:
        raise AppException(
            detail=(
                "Test checkout simulation is only available when PAYMENT_MODE='test' "
                "and PAYMENT_ALLOW_LIVE=false."
            ),
            code="TEST_PAYMENT_DISABLED",
            status_code=status.HTTP_403_FORBIDDEN,
        )


def test_initiate_order_payment(
    db: Session,
    *,
    buyer: User,
    order_id: UUID,
    payload: InitiatePaymentRequest | None = None,
    header_idempotency_key: str | None = None,
) -> InitiatePaymentResponse:
    """Initiate a local test-mode checkout attempt without calling external Razorpay APIs."""
    _require_test_payment_mode()
    order, existing_payments = _lock_order_and_payments(db, order_id)

    if order.buyer_id != buyer.id:
        raise AppException(
            detail="You do not have permission to initiate payment for another buyer's order.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if order.status == "cancelled":
        raise AppException(
            detail="Cancelled orders cannot accept new payments.",
            code="ORDER_CANCELLED",
            status_code=status.HTTP_409_CONFLICT,
        )

    if order.status == "completed":
        raise AppException(
            detail="Completed orders cannot initiate a new payment checkout.",
            code="ORDER_ALREADY_COMPLETED",
            status_code=status.HTTP_409_CONFLICT,
        )

    primary_capture = next((p for p in existing_payments if p.is_primary_capture), None)
    if primary_capture is not None or order.payment_status in (
        "paid",
        "refund_pending",
        "partially_refunded",
        "refunded",
    ):
        raise AppException(
            detail="This order has already been paid.",
            code="ORDER_ALREADY_PAID",
            status_code=status.HTTP_409_CONFLICT,
        )

    idem_key = _clean_text(
        (payload.idempotency_key if payload else None) or header_idempotency_key
    )
    if idem_key is not None:
        idem_match = db.scalar(
            select(Payment).where(Payment.idempotency_key == idem_key)
        )
        if idem_match is not None:
            if idem_match.order_id != order.id or idem_match.buyer_id != buyer.id:
                raise AppException(
                    detail="Idempotency key already belongs to another payment.",
                    code="IDEMPOTENCY_KEY_CONFLICT",
                    status_code=status.HTTP_409_CONFLICT,
                )
            if (
                idem_match.status in ACTIVE_UNPAID_ATTEMPT_STATUSES
                and idem_match.gateway_order_id
                and idem_match.gateway_order_id.startswith("demo_order_")
            ):
                return InitiatePaymentResponse(
                    payment_id=idem_match.id,
                    payment_reference=idem_match.payment_reference,
                    order_id=order.id,
                    order_number=order.order_number,
                    provider="razorpay",
                    mode="test",
                    gateway_key_id="demo_test_key",
                    gateway_order_id=idem_match.gateway_order_id,
                    amount=idem_match.amount,
                    amount_paise=idem_match.amount_paise,
                    currency=idem_match.currency,  # type: ignore[arg-type]
                    status=idem_match.status,  # type: ignore[arg-type]
                    buyer_name=buyer.full_name,
                    description=f"Agrimart Test Checkout • Order {order.order_number} ({order.crop_name})",
                )

    currency = settings.PAYMENT_CURRENCY
    if currency != "INR":
        raise AppException(
            detail=f"Unsupported payment currency '{currency}'.",
            code="UNSUPPORTED_CURRENCY",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    expected_amount = order.total_amount.quantize(Decimal("0.01"))
    expected_paise = to_paise(expected_amount)

    reusable_attempt = next(
        (
            p
            for p in reversed(existing_payments)
            if p.status in ACTIVE_UNPAID_ATTEMPT_STATUSES
            and p.gateway_order_id
            and p.gateway_order_id.startswith("demo_order_")
            and p.amount_paise == expected_paise
            and p.currency == currency
        ),
        None,
    )
    if reusable_attempt is not None:
        return InitiatePaymentResponse(
            payment_id=reusable_attempt.id,
            payment_reference=reusable_attempt.payment_reference,
            order_id=order.id,
            order_number=order.order_number,
            provider="razorpay",
            mode="test",
            gateway_key_id="demo_test_key",
            gateway_order_id=reusable_attempt.gateway_order_id or "",
            amount=reusable_attempt.amount,
            amount_paise=reusable_attempt.amount_paise,
            currency=reusable_attempt.currency,  # type: ignore[arg-type]
            status=reusable_attempt.status,  # type: ignore[arg-type]
            buyer_name=buyer.full_name,
            description=f"Agrimart Test Checkout • Order {order.order_number} ({order.crop_name})",
        )

    payment_ref = _next_sequence_reference(
        db,
        seq_name="payment_reference_seq",
        model_cls=Payment,
        col_attr=Payment.payment_reference,
        prefix="PAY",
    )
    demo_order_id = f"demo_order_{uuid4().hex[:16]}"

    payment = Payment(
        payment_reference=payment_ref,
        order_id=order.id,
        buyer_id=buyer.id,
        provider="razorpay",
        gateway_order_id=demo_order_id,
        amount=expected_amount,
        amount_paise=expected_paise,
        currency=currency,
        status="created",
        is_primary_capture=False,
        needs_reconciliation=False,
        gateway_signature_verified=False,
        gateway_response_ref={
            "demo_mode": True,
            "order_id": demo_order_id,
            "status": "created",
            "note": "Test / Demo Payment (No real money charged)",
        },
        idempotency_key=idem_key,
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)

    return InitiatePaymentResponse(
        payment_id=payment.id,
        payment_reference=payment.payment_reference,
        order_id=order.id,
        order_number=order.order_number,
        provider="razorpay",
        mode="test",
        gateway_key_id="demo_test_key",
        gateway_order_id=demo_order_id,
        amount=payment.amount,
        amount_paise=payment.amount_paise,
        currency=payment.currency,  # type: ignore[arg-type]
        status=payment.status,  # type: ignore[arg-type]
        buyer_name=buyer.full_name,
        description=f"Agrimart Test Checkout • Order {order.order_number} ({order.crop_name})",
    )


def test_complete_order_payment(
    db: Session,
    *,
    buyer: User,
    payload: TestCompletePaymentRequest,
) -> PaymentDetailResponse:
    """Complete a test-mode checkout attempt with simulated success or failure."""
    _require_test_payment_mode()
    gw_order_id = payload.gateway_order_id.strip()

    payment_lookup = db.scalar(
        select(Payment).where(Payment.gateway_order_id == gw_order_id)
    )
    if payment_lookup is None:
        raise AppException(
            detail="No matching test payment attempt found.",
            code="PAYMENT_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    order, order_payments = _lock_order_and_payments(db, payment_lookup.order_id)
    payment = next(p for p in order_payments if p.id == payment_lookup.id)

    if payment.buyer_id != buyer.id or order.buyer_id != buyer.id:
        raise AppException(
            detail="You do not have permission to complete another buyer's payment.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if not gw_order_id.startswith("demo_order_"):
        raise AppException(
            detail="Only test-mode demo payment attempts can use test checkout completion.",
            code="INVALID_TEST_PAYMENT",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    # Idempotent short-circuit if this attempt was already captured
    if payment.status in CAPTURED_LIKE_STATUSES:
        if payload.outcome == "success":
            return _to_payment_detail(_load_hydrated_payment_or_404(db, payment.id))
        raise AppException(
            detail="This payment has already been captured and cannot be marked failed.",
            code="ORDER_ALREADY_PAID",
            status_code=status.HTTP_409_CONFLICT,
        )

    if any(p.is_primary_capture for p in order_payments) or order.payment_status in (
        "paid",
        "refund_pending",
        "partially_refunded",
        "refunded",
    ):
        raise AppException(
            detail="This order has already been paid.",
            code="ORDER_ALREADY_PAID",
            status_code=status.HTTP_409_CONFLICT,
        )

    if payload.outcome == "success":
        demo_tx_id = f"DEMO_PAY_{uuid4().hex[:16].upper()}"
        _apply_verified_capture(
            db,
            order=order,
            all_order_payments=order_payments,
            payment=payment,
            gateway_payment_id=demo_tx_id,
            gateway_order_id=gw_order_id,
            payment_method=f"demo_{payload.payment_method}",
            sanitized_payload={
                "demo_mode": True,
                "id": demo_tx_id,
                "order_id": gw_order_id,
                "method": f"demo_{payload.payment_method}",
                "status": "captured",
                "amount": payment.amount_paise,
                "currency": payment.currency,
            },
            signature_verified=True,
            actor_user=buyer,
            actor_role="buyer",
            source_label="test checkout simulation",
        )
        db.commit()
        return _to_payment_detail(_load_hydrated_payment_or_404(db, payment.id))

    # Simulated failure: mark attempt failed without corrupting order state
    failure_msg = (
        _clean_text(payload.failure_reason)
        or "Simulated payment failure in Agrimart Test Checkout (no real money charged)."
    )
    payment.status = "failed"
    payment.payment_method = f"demo_{payload.payment_method}"
    payment.failure_code = "DEMO_PAYMENT_FAILED"
    payment.failure_reason = failure_msg
    if order.payment_status in ("pending", "failed", "pending_not_integrated"):
        order.payment_status = "failed"
        db.add(order)
    db.add(payment)
    _create_notification_once(
        db,
        user_id=buyer.id,
        notif_type="payment_failed",
        title=f"Test payment failed for {order.order_number}",
        message=failure_msg,
        reference_type="payment",
        reference_id=payment.id,
    )
    db.commit()
    return _to_payment_detail(_load_hydrated_payment_or_404(db, payment.id))


def process_webhook(
    db: Session,
    *,
    provider_name: str,
    provider: PaymentProvider,
    raw_body: bytes,
    signature_header: str | None,
    event_id_header: str | None,
) -> WebhookAckResponse:
    if provider_name.strip().lower() != provider.provider_name:
        raise AppException(
            detail=f"Unsupported payment webhook provider '{provider_name}'.",
            code="UNSUPPORTED_WEBHOOK_PROVIDER",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    provider.require_webhook_secret()

    if not signature_header or not provider.verify_webhook_signature(
        raw_body=raw_body, signature=signature_header
    ):
        raise AppException(
            detail="Invalid payment webhook signature.",
            code="INVALID_WEBHOOK_SIGNATURE",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    try:
        body_json = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AppException(
            detail="Malformed webhook JSON payload.",
            code="INVALID_WEBHOOK_PAYLOAD",
            status_code=status.HTTP_400_BAD_REQUEST,
        ) from exc

    if not isinstance(body_json, dict) or not body_json.get("event"):
        raise AppException(
            detail="Webhook payload missing required event structure.",
            code="INVALID_WEBHOOK_PAYLOAD",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    event_type = str(body_json["event"]).strip()
    event_id = (
        _clean_text(event_id_header)
        or _clean_text(body_json.get("id"))
        or f"sha256_{hashlib.sha256(raw_body).hexdigest()[:40]}"
    )

    payload_root = body_json.get("payload") if isinstance(body_json.get("payload"), dict) else {}
    payment_entity = (
        payload_root.get("payment", {}).get("entity")
        if isinstance(payload_root.get("payment"), dict)
        else None
    )
    refund_entity = (
        payload_root.get("refund", {}).get("entity")
        if isinstance(payload_root.get("refund"), dict)
        else None
    )

    gw_payment_id = (
        str(payment_entity.get("id")).strip()
        if isinstance(payment_entity, dict) and payment_entity.get("id")
        else (
            str(refund_entity.get("payment_id")).strip()
            if isinstance(refund_entity, dict) and refund_entity.get("payment_id")
            else None
        )
    )
    gw_order_id = (
        str(payment_entity.get("order_id")).strip()
        if isinstance(payment_entity, dict) and payment_entity.get("order_id")
        else None
    )
    gw_refund_id = (
        str(refund_entity.get("id")).strip()
        if isinstance(refund_entity, dict) and refund_entity.get("id")
        else None
    )

    sanitized_entity = sanitize_gateway_payload(
        refund_entity if isinstance(refund_entity, dict) else payment_entity
    )

    # Durable idempotency claim inside savepoint
    webhook_event = PaymentWebhookEvent(
        provider=provider.provider_name,
        event_id=event_id,
        event_type=event_type,
        gateway_order_id=gw_order_id,
        gateway_payment_id=gw_payment_id,
        gateway_refund_id=gw_refund_id,
        signature_verified=True,
        processing_status="received",
        sanitized_payload={"event": event_type, "entity": sanitized_entity},
    )
    try:
        with db.begin_nested():
            db.add(webhook_event)
            db.flush()
    except IntegrityError:
        logger.info("Duplicate webhook %s ignored safely", event_id)
        return WebhookAckResponse(
            status="ok",
            event_id=event_id,
            event_type=event_type,
            processing_status="duplicate",
            message="Webhook event already received.",
        )

    if event_type not in SUPPORTED_WEBHOOK_EVENTS:
        webhook_event.processing_status = "ignored"
        webhook_event.outcome_note = f"Unsupported webhook event type '{event_type}' ignored."
        webhook_event.processed_at = utc_now()
        db.add(webhook_event)
        db.commit()
        return WebhookAckResponse(
            status="ok",
            event_id=event_id,
            event_type=event_type,
            processing_status="ignored",
            message=webhook_event.outcome_note,
        )

    outcome_note = ""
    if event_type in ("payment.authorized", "payment.captured", "payment.failed"):
        if not isinstance(payment_entity, dict):
            webhook_event.processing_status = "failed"
            webhook_event.outcome_note = "Webhook missing payment entity."
            webhook_event.processed_at = utc_now()
            db.add(webhook_event)
            db.commit()
            raise AppException(
                detail="Webhook payload missing payment entity.",
                code="INVALID_WEBHOOK_PAYLOAD",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        target_payment = None
        if gw_order_id:
            target_payment = db.scalar(
                select(Payment).where(Payment.gateway_order_id == gw_order_id)
            )
        if target_payment is None and gw_payment_id:
            target_payment = db.scalar(
                select(Payment).where(Payment.gateway_payment_id == gw_payment_id)
            )

        if target_payment is None:
            webhook_event.processing_status = "ignored"
            webhook_event.outcome_note = "No local payment record matches webhook order/payment ID."
            webhook_event.processed_at = utc_now()
            db.add(webhook_event)
            db.commit()
            return WebhookAckResponse(
                status="ok",
                event_id=event_id,
                event_type=event_type,
                processing_status="ignored",
                message=webhook_event.outcome_note,
            )

        order, order_payments = _lock_order_and_payments(db, target_payment.order_id)
        payment = next(p for p in order_payments if p.id == target_payment.id)

        entity_amount = int(payment_entity.get("amount") or 0)
        entity_currency = str(payment_entity.get("currency") or "")
        entity_method = (
            str(payment_entity["method"]).strip() if payment_entity.get("method") else None
        )

        if event_type == "payment.authorized":
            if payment.status in CAPTURED_LIKE_STATUSES:
                outcome_note = "Ignored out-of-order payment.authorized after capture."
            elif payment.status in ("created", "pending", "failed"):
                if gw_payment_id and not payment.gateway_payment_id:
                    payment.gateway_payment_id = gw_payment_id
                if entity_method:
                    payment.payment_method = entity_method
                payment.status = "authorized"
                payment.gateway_signature_verified = True
                payment.gateway_response_ref = sanitized_entity
                db.add(payment)
                outcome_note = f"Payment {payment.payment_reference} marked authorized."
            else:
                outcome_note = f"Payment {payment.payment_reference} already {payment.status}."

        elif event_type == "payment.captured":
            if not gw_payment_id:
                webhook_event.processing_status = "failed"
                webhook_event.outcome_note = "Missing gateway payment id on payment.captured."
                webhook_event.processed_at = utc_now()
                db.add(webhook_event)
                db.commit()
                raise AppException(
                    detail="Webhook payment.captured missing payment ID.",
                    code="INVALID_WEBHOOK_PAYLOAD",
                    status_code=status.HTTP_400_BAD_REQUEST,
                )

            if entity_currency != payment.currency or entity_amount != payment.amount_paise:
                payment.status = "failed"
                payment.failure_code = "WEBHOOK_AMOUNT_MISMATCH"
                payment.failure_reason = (
                    f"Webhook amount/currency mismatch ({entity_amount} {entity_currency} "
                    f"vs expected {payment.amount_paise} {payment.currency})."
                )
                db.add(payment)
                outcome_note = payment.failure_reason
            else:
                changed = _apply_verified_capture(
                    db,
                    order=order,
                    all_order_payments=order_payments,
                    payment=payment,
                    gateway_payment_id=gw_payment_id,
                    gateway_order_id=gw_order_id,
                    payment_method=entity_method,
                    sanitized_payload=sanitized_entity,
                    signature_verified=True,
                    actor_user=None,
                    actor_role="admin",
                    source_label="webhook",
                )
                outcome_note = (
                    f"Payment {payment.payment_reference} captured via webhook."
                    if changed
                    else f"Payment {payment.payment_reference} already captured."
                )

        elif event_type == "payment.failed":
            if payment.status in CAPTURED_LIKE_STATUSES:
                outcome_note = "Ignored stale payment.failed because payment is already captured."
            else:
                if gw_payment_id and not payment.gateway_payment_id:
                    payment.gateway_payment_id = gw_payment_id
                if entity_method:
                    payment.payment_method = entity_method
                payment.status = "failed"
                payment.failure_code = (
                    str(payment_entity.get("error_code")).strip()
                    if payment_entity.get("error_code")
                    else "GATEWAY_PAYMENT_FAILED"
                )
                payment.failure_reason = (
                    str(payment_entity.get("error_description")).strip()
                    if payment_entity.get("error_description")
                    else "Payment failed at gateway."
                )
                payment.gateway_response_ref = sanitized_entity
                db.add(payment)
                if not any(p.is_primary_capture for p in order_payments) and order.payment_status in (
                    "pending",
                    "failed",
                ):
                    order.payment_status = "failed"
                    db.add(order)
                _create_notification_once(
                    db,
                    user_id=order.buyer_id,
                    notif_type="payment_failed",
                    title=f"Payment failed for {order.order_number}",
                    message=payment.failure_reason or "Gateway reported payment failure.",
                    reference_type="payment",
                    reference_id=payment.id,
                )
                outcome_note = f"Recorded failed payment {payment.payment_reference}."

    elif event_type in ("refund.processed", "refund.failed"):
        if not isinstance(refund_entity, dict) or not gw_refund_id:
            webhook_event.processing_status = "failed"
            webhook_event.outcome_note = "Webhook missing refund entity or refund id."
            webhook_event.processed_at = utc_now()
            db.add(webhook_event)
            db.commit()
            raise AppException(
                detail="Webhook payload missing refund ID.",
                code="INVALID_WEBHOOK_PAYLOAD",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        refund_lookup = db.scalar(
            select(PaymentRefund).where(PaymentRefund.gateway_refund_id == gw_refund_id)
        )
        if refund_lookup is None and gw_payment_id:
            target_payment = db.scalar(
                select(Payment).where(Payment.gateway_payment_id == gw_payment_id)
            )
            if target_payment is not None:
                order, order_payments = _lock_order_and_payments(db, target_payment.order_id)
                payment = next(p for p in order_payments if p.id == target_payment.id)
                refunds = _lock_refunds_for_payment(db, payment.id)
                refund_lookup = next(
                    (r for r in refunds if r.gateway_refund_id == gw_refund_id), None
                )
                if refund_lookup is None and event_type == "refund.processed":
                    # Create local audit refund entry for externally initiated dashboard refund
                    refund_amt_paise = int(refund_entity.get("amount") or payment.amount_paise)
                    refund_amt = (Decimal(refund_amt_paise) / Decimal("100")).quantize(Decimal("0.01"))
                    refund_ref = _next_sequence_reference(
                        db,
                        seq_name="refund_reference_seq",
                        model_cls=PaymentRefund,
                        col_attr=PaymentRefund.refund_reference,
                        prefix="RFD",
                    )
                    refund_lookup = PaymentRefund(
                        refund_reference=refund_ref,
                        payment_id=payment.id,
                        order_id=order.id,
                        initiated_by_id=order.buyer_id,
                        provider=provider.provider_name,
                        gateway_refund_id=gw_refund_id,
                        amount=refund_amt,
                        amount_paise=refund_amt_paise,
                        currency=str(refund_entity.get("currency") or "INR"),
                        status="processed",
                        reason="Recorded via gateway refund webhook",
                        gateway_response_ref=sanitized_entity,
                        processed_at=utc_now(),
                    )
                    db.add(refund_lookup)
                    refunds.append(refund_lookup)
                    _recompute_payment_and_order_refund_state(
                        db, order=order, payment=payment, refunds=refunds
                    )
                    _create_notification_once(
                        db,
                        user_id=order.buyer_id,
                        notif_type="refund_processed",
                        title=f"Refund processed for {order.order_number}",
                        message=f"Refund {refund_ref} of ₹{refund_amt} was processed by the gateway.",
                        reference_type="refund",
                        reference_id=refund_lookup.id,
                    )
                    outcome_note = f"Recorded external refund {refund_ref} via webhook."

        if refund_lookup is not None and not outcome_note:
            order, order_payments = _lock_order_and_payments(db, refund_lookup.order_id)
            payment = next(p for p in order_payments if p.id == refund_lookup.payment_id)
            refunds = _lock_refunds_for_payment(db, payment.id)
            refund = next(r for r in refunds if r.id == refund_lookup.id)

            if event_type == "refund.processed":
                if refund.status != "processed":
                    refund.status = "processed"
                    refund.processed_at = utc_now()
                    refund.failure_reason = None
                    refund.gateway_response_ref = sanitized_entity
                    db.add(refund)
                    _recompute_payment_and_order_refund_state(
                        db, order=order, payment=payment, refunds=refunds
                    )
                    _create_notification_once(
                        db,
                        user_id=order.buyer_id,
                        notif_type="refund_processed",
                        title=f"Refund completed for {order.order_number}",
                        message=f"Refund {refund.refund_reference} of ₹{refund.amount} succeeded.",
                        reference_type="refund",
                        reference_id=refund.id,
                    )
                    if order.farmer_id is not None:
                        _create_notification_once(
                            db,
                            user_id=order.farmer_id,
                            notif_type="refund_processed",
                            title=f"Refund completed for {order.order_number}",
                            message=f"Refund {refund.refund_reference} of ₹{refund.amount} completed.",
                            reference_type="refund",
                            reference_id=refund.id,
                        )
                    outcome_note = f"Refund {refund.refund_reference} marked processed."
                else:
                    outcome_note = f"Refund {refund.refund_reference} already processed."
            else:
                if refund.status == "processed":
                    outcome_note = "Ignored stale refund.failed because refund is already processed."
                else:
                    refund.status = "failed"
                    refund.failure_reason = (
                        str(refund_entity.get("failure_reason") or refund_entity.get("error_description") or "").strip()
                        or "Gateway reported refund failure."
                    )
                    refund.gateway_response_ref = sanitized_entity
                    db.add(refund)
                    _recompute_payment_and_order_refund_state(
                        db, order=order, payment=payment, refunds=refunds
                    )
                    _create_notification_once(
                        db,
                        user_id=order.buyer_id,
                        notif_type="refund_failed",
                        title=f"Refund failed for {order.order_number}",
                        message=refund.failure_reason,
                        reference_type="refund",
                        reference_id=refund.id,
                    )
                    outcome_note = f"Refund {refund.refund_reference} marked failed."
        elif not outcome_note:
            webhook_event.processing_status = "ignored"
            webhook_event.outcome_note = "No matching refund or payment found for webhook."
            webhook_event.processed_at = utc_now()
            db.add(webhook_event)
            db.commit()
            return WebhookAckResponse(
                status="ok",
                event_id=event_id,
                event_type=event_type,
                processing_status="ignored",
                message=webhook_event.outcome_note,
            )

    webhook_event.processing_status = "processed"
    webhook_event.outcome_note = outcome_note or f"Processed {event_type}."
    webhook_event.processed_at = utc_now()
    db.add(webhook_event)
    db.commit()

    return WebhookAckResponse(
        status="ok",
        event_id=event_id,
        event_type=event_type,
        processing_status="processed",
        message=webhook_event.outcome_note,
    )


def _execute_refund_locked(
    db: Session,
    *,
    order: Order,
    payment: Payment,
    refunds: list[PaymentRefund],
    actor: User,
    provider: PaymentProvider,
    amount: Decimal | None,
    reason: str | None,
    idem_key: str | None,
) -> PaymentRefund:
    if payment.status not in CAPTURED_LIKE_STATUSES or not payment.gateway_payment_id:
        raise AppException(
            detail=f"Payment in status '{payment.status}' cannot be refunded.",
            code="PAYMENT_NOT_REFUNDABLE",
            status_code=status.HTTP_409_CONFLICT,
        )

    if idem_key is not None:
        existing_idem = db.scalar(
            select(PaymentRefund).where(PaymentRefund.idempotency_key == idem_key)
        )
        if existing_idem is not None:
            if existing_idem.payment_id != payment.id:
                raise AppException(
                    detail="Refund idempotency key belongs to another payment.",
                    code="IDEMPOTENCY_KEY_CONFLICT",
                    status_code=status.HTTP_409_CONFLICT,
                )
            return existing_idem

    _, committed_amt = _sum_refunded_amounts(refunds)
    remaining_refundable = (payment.amount - committed_amt).quantize(Decimal("0.01"))
    if remaining_refundable <= Decimal("0.00"):
        raise AppException(
            detail="Captured payment balance is already fully refunded or pending refund.",
            code="NOTHING_TO_REFUND",
            status_code=status.HTTP_409_CONFLICT,
        )

    target_amount = (
        amount.quantize(Decimal("0.01")) if amount is not None else remaining_refundable
    )
    if target_amount <= Decimal("0.00") or target_amount > remaining_refundable:
        raise AppException(
            detail=(
                f"Requested refund ₹{target_amount} exceeds remaining refundable balance "
                f"₹{remaining_refundable}."
            ),
            code="REFUND_EXCEEDS_CAPTURED_AMOUNT",
            status_code=status.HTTP_409_CONFLICT,
        )

    target_paise = to_paise(target_amount)
    refund_ref = _next_sequence_reference(
        db,
        seq_name="refund_reference_seq",
        model_cls=PaymentRefund,
        col_attr=PaymentRefund.refund_reference,
        prefix="RFD",
    )

    clean_reason = _clean_text(reason) or "Order cancellation refund"
    provider.require_configured()

    try:
        gw_refund = provider.create_refund(
            gateway_payment_id=payment.gateway_payment_id,
            amount_paise=target_paise,
            receipt=refund_ref,
            notes={
                "order_number": order.order_number,
                "refund_reference": refund_ref,
                "reason": clean_reason,
            },
        )
    except AppException as exc:
        failed_refund = PaymentRefund(
            refund_reference=refund_ref,
            payment_id=payment.id,
            order_id=order.id,
            initiated_by_id=actor.id,
            provider=provider.provider_name,
            gateway_refund_id=None,
            amount=target_amount,
            amount_paise=target_paise,
            currency=payment.currency,
            status="failed",
            reason=clean_reason,
            idempotency_key=idem_key,
            failure_reason=exc.detail,
        )
        db.add(failed_refund)
        db.flush()
        _create_notification_once(
            db,
            user_id=order.buyer_id,
            notif_type="refund_failed",
            title=f"Refund attempt failed for {order.order_number}",
            message=exc.detail,
            reference_type="refund",
            reference_id=failed_refund.id,
        )
        raise

    mapped_status = "processed" if gw_refund.status == "processed" else "pending"
    refund = PaymentRefund(
        refund_reference=refund_ref,
        payment_id=payment.id,
        order_id=order.id,
        initiated_by_id=actor.id,
        provider=provider.provider_name,
        gateway_refund_id=gw_refund.gateway_refund_id,
        amount=target_amount,
        amount_paise=target_paise,
        currency=payment.currency,
        status=mapped_status,
        reason=clean_reason,
        idempotency_key=idem_key,
        gateway_response_ref=gw_refund.sanitized_payload,
        processed_at=utc_now() if mapped_status == "processed" else None,
    )
    db.add(refund)
    db.flush()
    refunds.append(refund)
    _recompute_payment_and_order_refund_state(
        db, order=order, payment=payment, refunds=refunds
    )

    notif_type = "refund_processed" if mapped_status == "processed" else "refund_initiated"
    _create_notification_once(
        db,
        user_id=order.buyer_id,
        notif_type=notif_type,
        title=(
            f"Refund processed for {order.order_number}"
            if mapped_status == "processed"
            else f"Refund initiated for {order.order_number}"
        ),
        message=(
            f"Refund {refund.refund_reference} of ₹{refund.amount} has status '{mapped_status}'."
        ),
        reference_type="refund",
        reference_id=refund.id,
    )
    return refund


def initiate_refund(
    db: Session,
    *,
    actor: User,
    payment_id: UUID,
    provider: PaymentProvider,
    payload: CreateRefundRequest | None = None,
    header_idempotency_key: str | None = None,
) -> PaymentRefundResponse:
    payment_lookup = db.scalar(select(Payment).where(Payment.id == payment_id))
    if payment_lookup is None:
        raise AppException(
            detail="Payment record not found.",
            code="PAYMENT_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    order, order_payments = _lock_order_and_payments(db, payment_lookup.order_id)
    payment = next(p for p in order_payments if p.id == payment_lookup.id)
    refunds = _lock_refunds_for_payment(db, payment.id)

    is_pool_creator = (
        actor.role == "farmer"
        and order.pool_id is not None
        and order.pool is not None
        and order.pool.creator_id == actor.id
    )
    is_authorized = (
        actor.role == "admin"
        or (actor.role == "buyer" and order.buyer_id == actor.id)
        or (actor.role == "farmer" and (order.farmer_id == actor.id or is_pool_creator))
    )
    if not is_authorized:
        raise AppException(
            detail="You do not have permission to refund this payment.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if order.status != "cancelled" and not payment.needs_reconciliation and actor.role != "admin":
        raise AppException(
            detail="Buyers and farmers can initiate refunds only on cancelled orders or duplicate-capture payments.",
            code="REFUND_REQUIRES_CANCELLED_ORDER",
            status_code=status.HTTP_409_CONFLICT,
        )

    if order.pool_id is not None and not payment.needs_reconciliation:
        settled_alloc = db.scalar(
            select(GroupOrderAllocation.id)
            .where(
                GroupOrderAllocation.order_id == order.id,
                GroupOrderAllocation.payout_status == "settled_manually",
            )
            .order_by(GroupOrderAllocation.id.asc())
            .with_for_update()
        )
        if settled_alloc is not None:
            raise AppException(
                detail="Cannot refund a collective order after farmer payouts have been manually settled.",
                code="SETTLED_ORDER_REFUND_FORBIDDEN",
                status_code=status.HTTP_409_CONFLICT,
            )

    idem_key = _clean_text(
        (payload.idempotency_key if payload else None) or header_idempotency_key
    )
    try:
        refund = _execute_refund_locked(
            db,
            order=order,
            payment=payment,
            refunds=refunds,
            actor=actor,
            provider=provider,
            amount=payload.amount if payload else None,
            reason=payload.reason if payload else None,
            idem_key=idem_key,
        )
    except AppException as exc:
        # Commit any persisted failed refund audit row cleanly before re-raising
        if exc.code in ("PAYMENT_GATEWAY_ERROR", "PAYMENT_GATEWAY_UNREACHABLE"):
            db.commit()
        raise

    db.commit()
    db.refresh(refund)
    return _to_refund_response(refund)


def coordinate_paid_order_cancellation(
    db: Session,
    *,
    actor: User,
    order: Order,
    reason: str | None,
    provider: PaymentProvider | None = None,
) -> None:
    """
    Coordinate refund initiation safely during paid order cancellation under active Order lock.

    Never claims 'refunded' until gateway confirms 'processed'.
    """
    payments = list(
        db.scalars(
            select(Payment)
            .where(Payment.order_id == order.id)
            .order_by(Payment.created_at.asc(), Payment.id.asc())
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()
    )
    captured_payments = [p for p in payments if p.status in CAPTURED_LIKE_STATUSES]
    if not captured_payments:
        if order.payment_status in ("pending", "failed"):
            # Mark any open uncaptured payment attempt cancelled
            for attempt in payments:
                if attempt.status in ("created", "pending", "authorized"):
                    attempt.status = "cancelled"
                    db.add(attempt)
        return

    order.payment_status = "refund_pending"
    db.add(order)

    active_provider = provider or RazorpayPaymentProvider.from_settings(settings)
    for cap in captured_payments:
        refunds = _lock_refunds_for_payment(db, cap.id)
        _, committed = _sum_refunded_amounts(refunds)
        if committed >= cap.amount:
            continue
        try:
            active_provider.require_configured()
            _execute_refund_locked(
                db,
                order=order,
                payment=cap,
                refunds=refunds,
                actor=actor,
                provider=active_provider,
                amount=None,
                reason=reason or "Cancelled order refund",
                idem_key=None,
            )
        except AppException as exc:
            # Keep cancellation and inventory restoration intact while keeping refund pending & retryable
            logger.warning(
                "Deferred or failed automatic refund on cancelled order %s: %s",
                order.order_number,
                exc.code,
            )
            order.payment_status = "refund_pending"
            db.add(order)


def _farmer_can_view_order_payment(order: Order | None, actor_id: UUID) -> bool:
    if order is None:
        return False
    if order.farmer_id == actor_id:
        return True
    if order.pool is not None and order.pool.creator_id == actor_id:
        return True
    return any(a.farmer_id == actor_id for a in (order.allocations or []))


def list_payment_refunds(
    db: Session,
    *,
    actor: User,
    payment_id: UUID,
) -> list[PaymentRefundResponse]:
    payment = _load_hydrated_payment_or_404(db, payment_id)
    order = payment.order
    if (
        actor.role != "admin"
        and payment.buyer_id != actor.id
        and not _farmer_can_view_order_payment(order, actor.id)
    ):
        raise AppException(
            detail="You do not have permission to view refunds for this payment.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    ordered = sorted(
        list(payment.refunds or []),
        key=lambda r: (_as_utc(r.created_at), str(r.id)),
    )
    return [_to_refund_response(r) for r in ordered]


def get_payment_detail(
    db: Session,
    *,
    actor: User,
    payment_id: UUID,
) -> PaymentDetailResponse:
    payment = _load_hydrated_payment_or_404(db, payment_id)
    order = payment.order
    if (
        actor.role != "admin"
        and payment.buyer_id != actor.id
        and not _farmer_can_view_order_payment(order, actor.id)
    ):
        raise AppException(
            detail="You do not have permission to view another user's payment.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return _to_payment_detail(
        payment,
        viewer_farmer_id=actor.id if actor.role == "farmer" else None,
    )


def list_buyer_payments(
    db: Session,
    *,
    buyer: User,
    order_id: UUID | None = None,
    status_filter: str | None = None,
    page: int = 1,
    page_size: int = 12,
) -> PaginatedResponse[PaymentSummaryResponse]:
    conditions = [Payment.buyer_id == buyer.id]
    if order_id is not None:
        conditions.append(Payment.order_id == order_id)
    if status_filter:
        conditions.append(Payment.status == status_filter)

    total = int(db.scalar(select(func.count(Payment.id)).where(*conditions)) or 0)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    rows = (
        db.scalars(
            select(Payment)
            .options(joinedload(Payment.order), selectinload(Payment.refunds))
            .where(*conditions)
            .order_by(Payment.created_at.desc(), Payment.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .all()
    )
    return PaginatedResponse[PaymentSummaryResponse](
        items=[_to_payment_summary(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def list_farmer_payments(
    db: Session,
    *,
    farmer: User,
    order_id: UUID | None = None,
    status_filter: str | None = None,
    page: int = 1,
    page_size: int = 12,
) -> PaginatedResponse[PaymentSummaryResponse]:
    alloc_order_ids = select(GroupOrderAllocation.order_id).where(
        GroupOrderAllocation.farmer_id == farmer.id
    )
    creator_pool_ids = select(GroupPool.id).where(GroupPool.creator_id == farmer.id)
    conditions = [
        or_(
            Order.farmer_id == farmer.id,
            Order.id.in_(alloc_order_ids),
            Order.pool_id.in_(creator_pool_ids),
        )
    ]
    if order_id is not None:
        conditions.append(Payment.order_id == order_id)
    if status_filter:
        conditions.append(Payment.status == status_filter)

    total = int(
        db.scalar(
            select(func.count(Payment.id))
            .select_from(Payment)
            .join(Order, Payment.order_id == Order.id)
            .where(*conditions)
        )
        or 0
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    rows = (
        db.scalars(
            select(Payment)
            .join(Order, Payment.order_id == Order.id)
            .options(
                joinedload(Payment.order).selectinload(Order.allocations),
                joinedload(Payment.order).joinedload(Order.pool),
                selectinload(Payment.refunds),
            )
            .where(*conditions)
            .order_by(Payment.created_at.desc(), Payment.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .all()
    )
    return PaginatedResponse[PaymentSummaryResponse](
        items=[_to_payment_summary(r, viewer_farmer_id=farmer.id) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
