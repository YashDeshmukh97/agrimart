from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.logistics import (
    DeliveryActionNoteRequest,
    DeliveryAttemptRequest,
    DeliveryDetailResponse,
    DeliveryProofSubmitRequest,
    DeliveryStatus,
    DeliverySummaryResponse,
    TransporterAvailabilityUpdateRequest,
    TransporterSummaryResponse,
)
from app.services import logistics_service

router = APIRouter(prefix="/transporter", tags=["Transporter Deliveries"])


@router.patch(
    "/availability",
    response_model=TransporterSummaryResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Update authenticated transporter availability status",
)
def update_my_availability(
    payload: TransporterAvailabilityUpdateRequest,
    current_user: User = Depends(require_roles("transporter")),
    db: Session = Depends(get_db),
) -> TransporterSummaryResponse:
    return logistics_service.update_transporter_availability(
        db, transporter=current_user, availability_status=payload.availability_status
    )


@router.get(
    "/deliveries",
    response_model=PaginatedResponse[DeliverySummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List deliveries assigned to the authenticated transporter only",
)
def list_assigned_deliveries(
    status_filter: DeliveryStatus | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    current_user: User = Depends(require_roles("transporter")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DeliverySummaryResponse]:
    return logistics_service.list_transporter_deliveries(
        db,
        transporter=current_user,
        status_filter=status_filter,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/deliveries/{delivery_id}",
    response_model=DeliveryDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Get assigned delivery details (unrelated deliveries forbidden)",
)
def get_assigned_delivery_detail(
    delivery_id: UUID,
    current_user: User = Depends(require_roles("transporter")),
    db: Session = Depends(get_db),
) -> DeliveryDetailResponse:
    return logistics_service.get_delivery_detail(
        db, user=current_user, delivery_id=delivery_id
    )


@router.post(
    "/deliveries/{delivery_id}/acknowledge",
    response_model=DeliveryDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Transporter acknowledges assignment",
)
def acknowledge_assignment(
    delivery_id: UUID,
    payload: DeliveryActionNoteRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("transporter")),
    db: Session = Depends(get_db),
) -> DeliveryDetailResponse:
    return logistics_service.acknowledge_transporter_assignment(
        db, transporter=current_user, delivery_id=delivery_id, payload=payload
    )


@router.post(
    "/deliveries/{delivery_id}/pickup",
    response_model=DeliveryDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Transporter confirms farm pickup and records pickup proof",
)
def confirm_pickup(
    delivery_id: UUID,
    payload: DeliveryActionNoteRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("transporter")),
    db: Session = Depends(get_db),
) -> DeliveryDetailResponse:
    return logistics_service.confirm_transporter_pickup(
        db, transporter=current_user, delivery_id=delivery_id, payload=payload
    )


@router.post(
    "/deliveries/{delivery_id}/in-transit",
    response_model=DeliveryDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Transporter marks shipment in transit",
)
def mark_in_transit(
    delivery_id: UUID,
    payload: DeliveryActionNoteRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("transporter")),
    db: Session = Depends(get_db),
) -> DeliveryDetailResponse:
    return logistics_service.mark_transporter_in_transit(
        db, transporter=current_user, delivery_id=delivery_id, payload=payload
    )


@router.post(
    "/deliveries/{delivery_id}/attempt",
    response_model=DeliveryDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Transporter records a delivery attempt or permanent failure",
)
def record_attempt(
    delivery_id: UUID,
    payload: DeliveryAttemptRequest,
    current_user: User = Depends(require_roles("transporter")),
    db: Session = Depends(get_db),
) -> DeliveryDetailResponse:
    return logistics_service.record_transporter_delivery_attempt(
        db, transporter=current_user, delivery_id=delivery_id, payload=payload
    )


@router.post(
    "/deliveries/{delivery_id}/proof",
    response_model=DeliveryDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Transporter submits proof of delivery and transitions delivery to delivered",
)
def submit_proof(
    delivery_id: UUID,
    payload: DeliveryProofSubmitRequest,
    current_user: User = Depends(require_roles("transporter")),
    db: Session = Depends(get_db),
) -> DeliveryDetailResponse:
    return logistics_service.submit_transporter_delivery_proof(
        db, transporter=current_user, delivery_id=delivery_id, payload=payload
    )
