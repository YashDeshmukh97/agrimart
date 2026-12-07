from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.logistics import (
    AdminAssignTransporterRequest,
    AdminCreateTransporterRequest,
    AdminLogisticsDashboardResponse,
    AdminUpdateTransporterStatusRequest,
    DeliveryDetailResponse,
    DeliveryMethod,
    DeliveryStatus,
    DeliverySummaryResponse,
    TransporterAccountStatus,
    TransporterSummaryResponse,
)
from app.services import logistics_service

router = APIRouter(prefix="/admin", tags=["Admin Logistics & Transporters"])


@router.get(
    "/logistics/summary",
    response_model=AdminLogisticsDashboardResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="Get real PostgreSQL logistics KPI summary for Admin",
)
def get_admin_logistics_summary(
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> AdminLogisticsDashboardResponse:
    return logistics_service.admin_logistics_dashboard(db)


@router.get(
    "/deliveries",
    response_model=PaginatedResponse[DeliverySummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List all platform deliveries for admin dispatch & oversight",
)
def admin_list_deliveries(
    status_filter: DeliveryStatus | None = Query(default=None, alias="status"),
    delivery_method: DeliveryMethod | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DeliverySummaryResponse]:
    return logistics_service.admin_list_deliveries(
        db,
        status_filter=status_filter,
        method_filter=delivery_method,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/deliveries/{delivery_id}",
    response_model=DeliveryDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Admin inspect any delivery, history, and proofs",
)
def admin_get_delivery_detail(
    delivery_id: UUID,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> DeliveryDetailResponse:
    return logistics_service.get_delivery_detail(db, user=current_user, delivery_id=delivery_id)


@router.post(
    "/deliveries/{delivery_id}/assign",
    response_model=DeliveryDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Admin assigns an active verified transporter to a delivery",
)
def admin_assign_transporter(
    delivery_id: UUID,
    payload: AdminAssignTransporterRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> DeliveryDetailResponse:
    return logistics_service.admin_assign_transporter(
        db, admin=current_user, delivery_id=delivery_id, payload=payload
    )


@router.post(
    "/deliveries/{delivery_id}/reassign",
    response_model=DeliveryDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Admin reassigns an active eligible delivery to another transporter",
)
def admin_reassign_transporter(
    delivery_id: UUID,
    payload: AdminAssignTransporterRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> DeliveryDetailResponse:
    return logistics_service.admin_reassign_transporter(
        db, admin=current_user, delivery_id=delivery_id, payload=payload
    )


@router.get(
    "/transporters",
    response_model=list[TransporterSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List transporters with optional account status or region filter",
)
def admin_list_transporters(
    account_status: TransporterAccountStatus | None = Query(default=None),
    region: str | None = Query(default=None, max_length=100),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> list[TransporterSummaryResponse]:
    return logistics_service.admin_list_transporters(
        db, account_status=account_status, region=region
    )


@router.post(
    "/transporters",
    response_model=TransporterSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Admin onboards a verified/pending transporter account",
)
def admin_create_transporter(
    payload: AdminCreateTransporterRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> TransporterSummaryResponse:
    return logistics_service.admin_create_transporter(
        db, admin=current_user, payload=payload
    )


@router.patch(
    "/transporters/{transporter_id}/status",
    response_model=TransporterSummaryResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Admin activates, deactivates, or suspends a transporter",
)
def admin_update_transporter_status(
    transporter_id: UUID,
    payload: AdminUpdateTransporterStatusRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> TransporterSummaryResponse:
    return logistics_service.admin_update_transporter_status(
        db, admin=current_user, transporter_id=transporter_id, payload=payload
    )
