from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.order import (
    ConvertBidToOrderRequest,
    OrderCancelRequest,
    OrderDecisionNoteRequest,
    OrderDetailResponse,
    OrderHistoryResponse,
    OrderStatus,
    OrderSummaryResponse,
)
from app.services import order_service
from app.services.payment_providers import PaymentProvider, get_payment_provider

router = APIRouter(prefix="/orders", tags=["Order Management"])


@router.post(
    "/from-bid/{bid_id}",
    response_model=OrderDetailResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Convert an accepted buyer bid into a confirmed Order and deduct stock atomically",
)
def create_order_from_bid(
    bid_id: UUID,
    payload: ConvertBidToOrderRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> OrderDetailResponse:
    return order_service.convert_bid_to_order(db, current_user, bid_id, payload)


@router.get(
    "/my",
    response_model=PaginatedResponse[OrderSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List authenticated buyer's orders with status filter, search, and pagination",
)
def list_my_orders(
    status_filter: OrderStatus | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[OrderSummaryResponse]:
    return order_service.list_buyer_orders(
        db=db,
        buyer=current_user,
        status_filter=status_filter,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{order_id}",
    response_model=OrderDetailResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Get full buyer order details and history",
)
def get_my_order_detail(
    order_id: UUID,
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> OrderDetailResponse:
    return order_service.get_buyer_order_detail(db, current_user, order_id)


@router.get(
    "/{order_id}/history",
    response_model=list[OrderHistoryResponse],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Get append-only chronological order status history",
)
def get_order_history(
    order_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OrderHistoryResponse]:
    return order_service.get_order_history(db, current_user, order_id)


@router.post(
    "/{order_id}/cancel",
    response_model=OrderDetailResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Cancel an eligible order before dispatch and restore stock once",
)
def cancel_order(
    order_id: UUID,
    payload: OrderCancelRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("buyer", "farmer")),
    provider: PaymentProvider = Depends(get_payment_provider),
    db: Session = Depends(get_db),
) -> OrderDetailResponse:
    return order_service.cancel_order(
        db,
        current_user,
        order_id,
        payload,
        provider=provider,
    )


@router.post(
    "/{order_id}/confirm-receipt",
    response_model=OrderDetailResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Buyer confirms delivery receipt (delivered -> completed)",
)
def confirm_order_receipt(
    order_id: UUID,
    payload: OrderDecisionNoteRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
) -> OrderDetailResponse:
    return order_service.confirm_receipt_by_buyer(db, current_user, order_id, payload)
