from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.order import (
    OrderDecisionNoteRequest,
    OrderDetailResponse,
    OrderStatus,
    OrderStatusUpdateRequest,
    OrderSummaryResponse,
)
from app.services import order_service

router = APIRouter(prefix="/farmer/orders", tags=["Farmer Order Management"])


@router.get(
    "",
    response_model=PaginatedResponse[OrderSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List orders on the authenticated farmer's crop listings",
)
def list_farmer_orders(
    status_filter: OrderStatus | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[OrderSummaryResponse]:
    return order_service.list_farmer_orders(
        db=db,
        farmer=current_user,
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
    summary="Get incoming order detail and history for farmer",
)
def get_farmer_order_detail(
    order_id: UUID,
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> OrderDetailResponse:
    return order_service.get_farmer_order_detail(db, current_user, order_id)


@router.post(
    "/{order_id}/confirm",
    response_model=OrderDetailResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Confirm a placed order (placed -> confirmed)",
)
def confirm_order(
    order_id: UUID,
    payload: OrderDecisionNoteRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> OrderDetailResponse:
    return order_service.confirm_order_by_farmer(db, current_user, order_id, payload)


@router.post(
    "/{order_id}/status",
    response_model=OrderDetailResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Advance farmer fulfilment status sequentially",
)
def update_farmer_order_status(
    order_id: UUID,
    payload: OrderStatusUpdateRequest,
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> OrderDetailResponse:
    return order_service.update_order_status_by_farmer(
        db,
        current_user,
        order_id,
        payload.status,
        note=payload.note,
    )
