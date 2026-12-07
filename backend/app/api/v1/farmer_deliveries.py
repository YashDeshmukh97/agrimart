from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.logistics import (
    DeliveryActionNoteRequest,
    DeliveryDetailResponse,
    DeliveryMethod,
    DeliveryStatus,
    DeliverySummaryResponse,
)
from app.services import logistics_service

router = APIRouter(prefix="/farmer/deliveries", tags=["Farmer Logistics"])


@router.get(
    "",
    response_model=PaginatedResponse[DeliverySummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List pickup and dispatch deliveries on the farmer's crop orders",
)
def list_farmer_deliveries(
    status_filter: DeliveryStatus | None = Query(default=None, alias="status"),
    delivery_method: DeliveryMethod | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DeliverySummaryResponse]:
    return logistics_service.list_farmer_deliveries(
        db,
        farmer=current_user,
        status_filter=status_filter,
        method_filter=delivery_method,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{delivery_id}",
    response_model=DeliveryDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Get delivery details for farmer's own crop order",
)
def get_farmer_delivery_detail(
    delivery_id: UUID,
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> DeliveryDetailResponse:
    return logistics_service.get_delivery_detail(db, user=current_user, delivery_id=delivery_id)


@router.post(
    "/{delivery_id}/ready",
    response_model=DeliveryDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Farmer marks agricultural produce graded & ready for pickup",
)
def mark_delivery_ready(
    delivery_id: UUID,
    payload: DeliveryActionNoteRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> DeliveryDetailResponse:
    return logistics_service.mark_delivery_ready_by_farmer(
        db, farmer=current_user, delivery_id=delivery_id, payload=payload
    )


@router.post(
    "/{delivery_id}/handover",
    response_model=DeliveryDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Farmer records produce handover confirmation for buyer pickup or transporter",
)
def record_delivery_handover(
    delivery_id: UUID,
    payload: DeliveryActionNoteRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
) -> DeliveryDetailResponse:
    return logistics_service.record_farmer_handover(
        db, farmer=current_user, delivery_id=delivery_id, payload=payload
    )
