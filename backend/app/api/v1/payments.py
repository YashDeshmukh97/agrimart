from uuid import UUID

from fastapi import APIRouter, Body, Depends, Header, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.payment import (
    CreateRefundRequest,
    InitiatePaymentRequest,
    InitiatePaymentResponse,
    PaymentDetailResponse,
    PaymentGatewayConfigResponse,
    PaymentRefundResponse,
    PaymentStatus,
    PaymentSummaryResponse,
    RecordPaymentFailureRequest,
    TestCompletePaymentRequest,
    VerifyPaymentRequest,
    WebhookAckResponse,
)
from app.services import payment_service
from app.services.payment_providers import PaymentProvider, get_payment_provider

router = APIRouter(prefix="/payments", tags=["Payment Processing"])


@router.get(
    "/config",
    response_model=PaymentGatewayConfigResponse,
    summary="Inspect non-secret payment gateway mode and configuration readiness",
)
def get_payment_gateway_config() -> PaymentGatewayConfigResponse:
    return payment_service.get_gateway_config()


@router.post(
    "/orders/{order_id}/initiate",
    response_model=InitiatePaymentResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Initiate gateway checkout order for an eligible buyer order",
)
def initiate_order_payment(
    order_id: UUID,
    payload: InitiatePaymentRequest | None = Body(default=None),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(require_roles("buyer")),
    provider: PaymentProvider = Depends(get_payment_provider),
    db: Session = Depends(get_db),
) -> InitiatePaymentResponse:
    return payment_service.initiate_order_payment(
        db,
        buyer=current_user,
        order_id=order_id,
        provider=provider,
        payload=payload,
        header_idempotency_key=idempotency_key,
    )


@router.post(
    "/orders/{order_id}/test-initiate",
    response_model=InitiatePaymentResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Initiate a local test-mode checkout attempt (PAYMENT_MODE=test only)",
)
def test_initiate_order_payment(
    order_id: UUID,
    payload: InitiatePaymentRequest | None = Body(default=None),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> InitiatePaymentResponse:
    return payment_service.test_initiate_order_payment(
        db,
        buyer=current_user,
        order_id=order_id,
        payload=payload,
        header_idempotency_key=idempotency_key,
    )


@router.post(
    "/test-complete",
    response_model=PaymentDetailResponse,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Simulate test-mode payment success or failure (PAYMENT_MODE=test only)",
)
def test_complete_order_payment(
    payload: TestCompletePaymentRequest,
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> PaymentDetailResponse:
    return payment_service.test_complete_order_payment(
        db,
        buyer=current_user,
        payload=payload,
    )


@router.post(
    "/verify",
    response_model=PaymentDetailResponse,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Verify checkout cryptographic signature and gateway capture status",
)
def verify_order_payment(
    payload: VerifyPaymentRequest,
    current_user: User = Depends(require_roles("buyer")),
    provider: PaymentProvider = Depends(get_payment_provider),
    db: Session = Depends(get_db),
) -> PaymentDetailResponse:
    return payment_service.verify_order_payment(
        db,
        buyer=current_user,
        provider=provider,
        payload=payload,
    )


@router.post(
    "/failure",
    response_model=PaymentDetailResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Record buyer checkout failure/cancellation for retry visibility",
)
def record_payment_failure(
    payload: RecordPaymentFailureRequest,
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> PaymentDetailResponse:
    return payment_service.record_payment_failure(
        db,
        buyer=current_user,
        payload=payload,
    )


@router.get(
    "/my",
    response_model=PaginatedResponse[PaymentSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List authenticated buyer's payment attempts and receipts",
)
def list_my_payments(
    order_id: UUID | None = Query(default=None),
    status_filter: PaymentStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[PaymentSummaryResponse]:
    return payment_service.list_buyer_payments(
        db,
        buyer=current_user,
        order_id=order_id,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{payment_id}",
    response_model=PaymentDetailResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Get sanitized payment details and refund history",
)
def get_payment_detail(
    payment_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaymentDetailResponse:
    return payment_service.get_payment_detail(
        db,
        actor=current_user,
        payment_id=payment_id,
    )


@router.post(
    "/{payment_id}/refunds",
    response_model=PaymentRefundResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Initiate full or partial refund for an eligible captured payment",
)
def create_payment_refund(
    payment_id: UUID,
    payload: CreateRefundRequest | None = Body(default=None),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(require_roles("buyer", "farmer", "admin")),
    provider: PaymentProvider = Depends(get_payment_provider),
    db: Session = Depends(get_db),
) -> PaymentRefundResponse:
    return payment_service.initiate_refund(
        db,
        actor=current_user,
        payment_id=payment_id,
        provider=provider,
        payload=payload,
        header_idempotency_key=idempotency_key,
    )


@router.get(
    "/{payment_id}/refunds",
    response_model=list[PaymentRefundResponse],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="List refunds recorded against a payment",
)
def list_payment_refunds(
    payment_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PaymentRefundResponse]:
    return payment_service.list_payment_refunds(
        db,
        actor=current_user,
        payment_id=payment_id,
    )


@router.post(
    "/webhooks/{provider_name}",
    response_model=WebhookAckResponse,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Receive and verify asynchronous gateway webhook events using raw request body",
)
async def handle_payment_webhook(
    provider_name: str,
    request: Request,
    razorpay_signature: str | None = Header(default=None, alias="X-Razorpay-Signature"),
    razorpay_event_id: str | None = Header(default=None, alias="X-Razorpay-Event-Id"),
    provider: PaymentProvider = Depends(get_payment_provider),
    db: Session = Depends(get_db),
) -> WebhookAckResponse:
    raw_body = await request.body()
    return payment_service.process_webhook(
        db,
        provider_name=provider_name,
        provider=provider,
        raw_body=raw_body,
        signature_header=razorpay_signature,
        event_id_header=razorpay_event_id,
    )
