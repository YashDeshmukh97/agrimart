from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Header, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.metrics import get_operational_metrics, render_prometheus_metrics
from app.db.session import get_db
from app.models.user import User
from app.schemas.admin import (
    AdminAnalyticsResponse,
    AdminAuditLogResponse,
    AdminBidDetailResponse,
    AdminBidSummaryResponse,
    AdminBuyerDetailResponse,
    AdminBuyerSummaryResponse,
    AdminControlCenterInfoResponse,
    AdminCropDetailResponse,
    AdminCropModerationRequest,
    AdminCropSummaryResponse,
    AdminDashboardKPIsResponse,
    AdminFarmerSummaryResponse,
    AdminOrderDetailResponse,
    AdminOrderSummaryResponse,
    AdminPaymentDetailResponse,
    AdminPaymentSummaryResponse,
    AdminReasonOptionalRequest,
    AdminReasonRequiredRequest,
    AdminRefundRequest,
    AdminReportResponse,
    AdminReportType,
    AdminUserDetailResponse,
    AdminUserStatusUpdateRequest,
    AdminUserSummaryResponse,
)
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.payment import PaymentRefundResponse
from app.services import admin_service
from app.services.payment_providers import PaymentProvider, get_payment_provider

router = APIRouter(prefix="/admin", tags=["Admin Control Center"])


@router.get(
    "",
    response_model=AdminControlCenterInfoResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="Admin Control Center status metadata",
)
def admin_root_info(
    _current_user: User = Depends(require_roles("admin")),
) -> AdminControlCenterInfoResponse:
    return AdminControlCenterInfoResponse(
        module="Admin Control Center",
        status="active",
        endpoints_prefix="/api/v1/admin",
    )


@router.get(
    "/dashboard",
    response_model=AdminDashboardKPIsResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="Get real PostgreSQL SQL-aggregated KPIs for the Admin Control Center",
)
def get_admin_dashboard(
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> AdminDashboardKPIsResponse:
    return admin_service.get_admin_dashboard_kpis(db)


@router.get(
    "/analytics",
    response_model=AdminAnalyticsResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="Get PostgreSQL-backed time-series and distribution analytics",
)
def get_admin_analytics(
    days: int = Query(default=30, ge=1, le=365),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> AdminAnalyticsResponse:
    return admin_service.get_admin_analytics(db, days=days)


@router.get(
    "/users",
    response_model=PaginatedResponse[AdminUserSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="Search and filter all platform user accounts",
)
def list_users(
    search: str | None = Query(default=None, max_length=120),
    role: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AdminUserSummaryResponse]:
    return admin_service.list_users(
        db,
        search=search,
        role=role,
        is_active=is_active,
        from_date=from_date,
        to_date=to_date,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/users/{user_id}",
    response_model=AdminUserDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Get user account details, linked profile, activity counts, and audit events",
)
def get_user_detail(
    user_id: UUID,
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> AdminUserDetailResponse:
    return admin_service.get_user_detail(db, user_id=user_id)


@router.patch(
    "/users/{user_id}/status",
    response_model=AdminUserSummaryResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Activate, deactivate, suspend, or reactivate a user account (audited)",
)
def update_user_status(
    user_id: UUID,
    payload: AdminUserStatusUpdateRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> AdminUserSummaryResponse:
    return admin_service.update_user_account_status(
        db, admin=current_user, target_user_id=user_id, payload=payload
    )


@router.get(
    "/farmers",
    response_model=PaginatedResponse[AdminFarmerSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List farmers with farm metadata, verification status, and listing/order activity",
)
def list_farmers(
    search: str | None = Query(default=None, max_length=120),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AdminFarmerSummaryResponse]:
    return admin_service.list_farmers(
        db, search=search, status_filter=status_filter, page=page, page_size=page_size
    )


@router.post(
    "/farmers/{farmer_id}/verify",
    response_model=AdminFarmerSummaryResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Verify a farmer account (audited)",
)
def verify_farmer(
    farmer_id: UUID,
    payload: AdminReasonOptionalRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> AdminFarmerSummaryResponse:
    return admin_service.moderate_farmer_verification(
        db,
        admin=current_user,
        farmer_id=farmer_id,
        action="verify",
        reason=payload.reason if payload else None,
    )


@router.post(
    "/farmers/{farmer_id}/reject",
    response_model=AdminFarmerSummaryResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Reject farmer verification with audited reason",
)
def reject_farmer(
    farmer_id: UUID,
    payload: AdminReasonRequiredRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> AdminFarmerSummaryResponse:
    return admin_service.moderate_farmer_verification(
        db,
        admin=current_user,
        farmer_id=farmer_id,
        action="reject",
        reason=payload.reason,
    )


@router.post(
    "/farmers/{farmer_id}/suspend",
    response_model=AdminFarmerSummaryResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Suspend a farmer account with audited reason",
)
def suspend_farmer(
    farmer_id: UUID,
    payload: AdminReasonRequiredRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> AdminFarmerSummaryResponse:
    return admin_service.moderate_farmer_verification(
        db,
        admin=current_user,
        farmer_id=farmer_id,
        action="suspend",
        reason=payload.reason,
    )


@router.post(
    "/farmers/{farmer_id}/reactivate",
    response_model=AdminFarmerSummaryResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Reactivate a suspended farmer account (audited)",
)
def reactivate_farmer(
    farmer_id: UUID,
    payload: AdminReasonOptionalRequest | None = Body(default=None),
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> AdminFarmerSummaryResponse:
    return admin_service.moderate_farmer_verification(
        db,
        admin=current_user,
        farmer_id=farmer_id,
        action="reactivate",
        reason=payload.reason if payload else None,
    )


@router.get(
    "/buyers",
    response_model=PaginatedResponse[AdminBuyerSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List buyer accounts with business metadata and order/bid aggregates",
)
def list_buyers(
    search: str | None = Query(default=None, max_length=120),
    is_active: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AdminBuyerSummaryResponse]:
    return admin_service.list_buyers(
        db, search=search, is_active=is_active, page=page, page_size=page_size
    )


@router.get(
    "/buyers/{buyer_id}",
    response_model=AdminBuyerDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Inspect buyer organization profile and recent non-secret bids/orders",
)
def get_buyer_detail(
    buyer_id: UUID,
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> AdminBuyerDetailResponse:
    return admin_service.get_buyer_detail(db, buyer_id=buyer_id)


@router.get(
    "/crops",
    response_model=PaginatedResponse[AdminCropSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="List and filter crop listings for admin moderation",
)
def list_crops(
    search: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None),
    farmer_id: UUID | None = Query(default=None),
    location: str | None = Query(default=None, max_length=120),
    status_filter: str | None = Query(default=None, alias="status"),
    moderation_status: str | None = Query(default=None),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AdminCropSummaryResponse]:
    return admin_service.list_crops(
        db,
        search=search,
        category=category,
        farmer_id=farmer_id,
        location=location,
        status_filter=status_filter,
        moderation_status=moderation_status,
        from_date=from_date,
        to_date=to_date,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/crops/{crop_id}",
    response_model=AdminCropDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Get crop listing moderation details and audit decisions",
)
def get_crop_detail(
    crop_id: UUID,
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> AdminCropDetailResponse:
    return admin_service.get_crop_detail(db, crop_id=crop_id)


@router.post(
    "/crops/{crop_id}/moderate",
    response_model=AdminCropDetailResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Apply audited crop listing moderation action respecting archive & inventory rules",
)
def moderate_crop(
    crop_id: UUID,
    payload: AdminCropModerationRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> AdminCropDetailResponse:
    return admin_service.moderate_crop_listing(
        db, admin=current_user, crop_id=crop_id, payload=payload
    )


@router.get(
    "/orders",
    response_model=PaginatedResponse[AdminOrderSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="Monitor platform orders with payment & delivery cross-references",
)
def list_orders(
    search: str | None = Query(default=None, max_length=120),
    order_status: str | None = Query(default=None, alias="status"),
    payment_status: str | None = Query(default=None),
    delivery_method: str | None = Query(default=None),
    delivery_status: str | None = Query(default=None),
    buyer_id: UUID | None = Query(default=None),
    farmer_id: UUID | None = Query(default=None),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AdminOrderSummaryResponse]:
    return admin_service.list_orders(
        db,
        search=search,
        order_status=order_status,
        payment_status=payment_status,
        delivery_method=delivery_method,
        delivery_status=delivery_status,
        buyer_id=buyer_id,
        farmer_id=farmer_id,
        from_date=from_date,
        to_date=to_date,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/orders/{order_id}",
    response_model=AdminOrderDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Inspect read-only order details and audit history",
)
def get_order_detail(
    order_id: UUID,
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> AdminOrderDetailResponse:
    return admin_service.get_order_detail(db, order_id=order_id)


@router.get(
    "/bids",
    response_model=PaginatedResponse[AdminBidSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="Monitor platform bidding activity",
)
def list_bids(
    search: str | None = Query(default=None, max_length=120),
    bid_status: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AdminBidSummaryResponse]:
    return admin_service.list_bids(
        db, search=search, bid_status=bid_status, page=page, page_size=page_size
    )


@router.get(
    "/bids/{bid_id}",
    response_model=AdminBidDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Inspect bid and immutable negotiation timeline",
)
def get_bid_detail(
    bid_id: UUID,
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> AdminBidDetailResponse:
    return admin_service.get_bid_detail(db, bid_id=bid_id)


@router.get(
    "/payments",
    response_model=PaginatedResponse[AdminPaymentSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="Monitor gateway payments, refund states, and reconciliation queue",
)
def list_payments(
    search: str | None = Query(default=None, max_length=120),
    payment_status: str | None = Query(default=None, alias="status"),
    refund_status: str | None = Query(default=None),
    reconciliation_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AdminPaymentSummaryResponse]:
    return admin_service.list_payments(
        db,
        search=search,
        payment_status=payment_status,
        refund_status=refund_status,
        reconciliation_only=reconciliation_only,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/payments/reconciliation",
    response_model=PaginatedResponse[AdminPaymentSummaryResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="Dedicated reconciliation-required payments queue",
)
def list_reconciliation_payments(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AdminPaymentSummaryResponse]:
    return admin_service.list_payments(
        db, reconciliation_only=True, page=page, page_size=page_size
    )


@router.get(
    "/payments/{payment_id}",
    response_model=AdminPaymentDetailResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Inspect sanitized payment detail, refund history, and webhook events",
)
def get_payment_detail(
    payment_id: UUID,
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> AdminPaymentDetailResponse:
    return admin_service.get_payment_detail(db, payment_id=payment_id)


@router.post(
    "/payments/{payment_id}/refund",
    response_model=PaymentRefundResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Initiate audited refund via Phase 8 payment gateway service",
)
def admin_initiate_refund(
    payment_id: UUID,
    payload: AdminRefundRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(require_roles("admin")),
    provider: PaymentProvider = Depends(get_payment_provider),
    db: Session = Depends(get_db),
) -> PaymentRefundResponse:
    return admin_service.initiate_admin_refund(
        db,
        admin=current_user,
        payment_id=payment_id,
        provider=provider,
        payload=payload,
        idempotency_key=idempotency_key,
    )


@router.get(
    "/audit-logs",
    response_model=PaginatedResponse[AdminAuditLogResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="View append-only administrative audit logs",
)
def list_audit_logs(
    action: str | None = Query(default=None, max_length=60),
    target_type: str | None = Query(default=None, max_length=40),
    outcome: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AdminAuditLogResponse]:
    return admin_service.list_audit_logs(
        db,
        action=action,
        target_type=target_type,
        outcome=outcome,
        search=search,
        from_date=from_date,
        to_date=to_date,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/reports/{report_type}",
    response_model=AdminReportResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Generate paginated database-backed operational reports",
)
def get_report(
    report_type: AdminReportType,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    role: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> AdminReportResponse:
    return admin_service.get_report(
        db,
        report_type=report_type,
        from_date=from_date,
        to_date=to_date,
        role=role,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/reports/{report_type}/export",
    responses={
        200: {"content": {"text/csv": {}}},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
    },
    summary="Export operational report as formula-safe CSV (audited & throttled)",
)
def export_report_csv(
    report_type: AdminReportType,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    role: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> Response:
    csv_body = admin_service.export_report_csv(
        db,
        admin=current_user,
        report_type=report_type,
        from_date=from_date,
        to_date=to_date,
        role=role,
        status_filter=status_filter,
    )
    filename = f"agrimart-{report_type}-report.csv"
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


@router.get(
    "/metrics",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="Admin-protected operational HTTP, dependency, and domain failure metrics",
)
def get_admin_metrics(
    format: Literal["json", "prometheus"] = Query(default="json"),
    _current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    data = get_operational_metrics(db)
    if format == "prometheus":
        return Response(
            content=render_prometheus_metrics(data),
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )
    return data
