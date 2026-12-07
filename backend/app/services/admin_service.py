import csv
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import io
import math
from typing import Any
from uuid import UUID

from fastapi import status
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppException
from app.db.base import utc_now
from app.models.auth import RefreshToken
from app.models.bid import Bid, BidNegotiation
from app.models.crop import CropListing
from app.models.logistics import Delivery, TransporterProfile
from app.models.order import Order, OrderHistory
from app.models.payment import Payment, PaymentRefund, PaymentWebhookEvent
from app.models.system import AdminAuditLog
from app.models.user import BuyerProfile, FarmerProfile, User
from app.schemas.admin import (
    AdminAnalyticsResponse,
    AdminAuditLogResponse,
    AdminBidDetailResponse,
    AdminBidNegotiationItem,
    AdminBidSummaryResponse,
    AdminBuyerBidPreview,
    AdminBuyerDetailResponse,
    AdminBuyerSummaryResponse,
    AdminCropDetailResponse,
    AdminCropModerationRequest,
    AdminCropSummaryResponse,
    AdminDashboardKPIsResponse,
    AdminFarmerSummaryResponse,
    AdminFinancialSummary,
    AdminLinkedCropPreview,
    AdminLinkedOrderPreview,
    AdminOrderDetailResponse,
    AdminOrderHistoryItem,
    AdminOrderSummaryResponse,
    AdminPaymentDetailResponse,
    AdminPaymentSummaryResponse,
    AdminRefundRequest,
    AdminRefundSummaryItem,
    AdminReportResponse,
    AdminReportType,
    AdminUserActivitySummary,
    AdminUserDetailResponse,
    AdminUserStatusUpdateRequest,
    AdminUserSummaryResponse,
    AdminWebhookSummaryItem,
    DateCountValuePoint,
    FarmerBuyerGrowthPoint,
    LabelCountPoint,
    OrderOutcomePoint,
)
from app.schemas.common import PaginatedResponse
from app.schemas.payment import CreateRefundRequest, PaymentRefundResponse
from app.services import audit_service, auth_service, crop_service, notification_service, payment_service
from app.services.payment_providers import PaymentProvider

FORMULA_INJECTION_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _clean_opt(value: str | None) -> str | None:
    if value is None:
        return None
    trimmed = value.strip()
    return trimmed or None


def _date_bounds(
    from_date: date | None, to_date: date | None
) -> tuple[datetime | None, datetime | None]:
    start_dt = (
        datetime.combine(from_date, time.min, tzinfo=timezone.utc) if from_date else None
    )
    end_dt = (
        datetime.combine(to_date, time.max, tzinfo=timezone.utc) if to_date else None
    )
    return start_dt, end_dt


def _to_date_str(raw: Any) -> str:
    if isinstance(raw, datetime):
        return raw.date().isoformat()
    if isinstance(raw, date):
        return raw.isoformat()
    return str(raw)[:10]


def _csv_safe_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection (=, +, -, @, TAB, CR) safely."""
    if value is None:
        return ""
    text = str(value)
    stripped = text.lstrip(" ")
    if text.startswith(FORMULA_INJECTION_PREFIXES) or stripped.startswith(
        FORMULA_INJECTION_PREFIXES
    ):
        return "'" + text
    return text


def _build_audit_log_items(db: Session, rows: list[AdminAuditLog]) -> list[AdminAuditLogResponse]:
    admin_ids = {row.admin_id for row in rows}
    names: dict[UUID, str] = {}
    if admin_ids:
        for uid, name in db.execute(
            select(User.id, User.full_name).where(User.id.in_(admin_ids))
        ).all():
            names[uid] = name

    return [
        AdminAuditLogResponse(
            id=row.id,
            admin_id=row.admin_id,
            admin_name=names.get(row.admin_id, "Admin"),
            action=row.action,
            target_type=row.target_type,
            target_id=row.target_id,
            request_id=row.request_id,
            outcome=row.outcome,  # type: ignore[arg-type]
            details=row.details or {},
            created_at=row.created_at,
        )
        for row in rows
    ]


# ---------------------------------------------------------------------------
# 1. Centralized Admin Dashboard & Analytics (SQL Aggregation Only)
# ---------------------------------------------------------------------------


def get_admin_dashboard_kpis(db: Session) -> AdminDashboardKPIsResponse:
    user_row = db.execute(
        select(
            func.count(User.id),
            func.coalesce(
                func.sum(case((User.role == "farmer", case((User.is_active.is_(True), 1), else_=0)), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(case((User.role == "buyer", case((User.is_active.is_(True), 1), else_=0)), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            User.role == "farmer",
                            case((User.verification_status == "pending", 1), else_=0),
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        )
    ).one()

    tp_row = db.execute(
        select(
            func.coalesce(
                func.sum(case((TransporterProfile.account_status == "active", 1), else_=0)), 0
            ),
            func.coalesce(
                func.sum(
                    case((TransporterProfile.account_status == "pending_verification", 1), else_=0)
                ),
                0,
            ),
        )
    ).one()

    crop_row = db.execute(
        select(
            func.count(CropListing.id),
            func.coalesce(func.sum(case((CropListing.status == "active", 1), else_=0)), 0),
            func.coalesce(
                func.sum(
                    case(
                        (CropListing.moderation_status.in_(["flagged", "under_review"]), 1),
                        else_=0,
                    )
                ),
                0,
            ),
        )
    ).one()

    order_row = db.execute(
        select(
            func.count(Order.id),
            func.coalesce(
                func.sum(
                    case(
                        (
                            Order.status.in_(
                                [
                                    "placed",
                                    "confirmed",
                                    "processing",
                                    "ready_for_pickup",
                                    "dispatched",
                                    "delivered",
                                    "pending_confirmation",
                                    "packed",
                                    "in_transit",
                                ]
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(func.sum(case((Order.status == "completed", 1), else_=0)), 0),
            func.coalesce(func.sum(case((Order.status == "cancelled", 1), else_=0)), 0),
            func.coalesce(func.sum(Order.total_amount), Decimal("0.00")),
            func.coalesce(
                func.sum(
                    case((Order.status == "completed", Order.total_amount), else_=Decimal("0.00"))
                ),
                Decimal("0.00"),
            ),
        )
    ).one()

    bid_row = db.execute(
        select(
            func.count(Bid.id),
            func.coalesce(func.sum(case((Bid.status == "accepted", 1), else_=0)), 0),
        )
    ).one()

    delivery_row = db.execute(
        select(
            func.count(Delivery.id),
            func.coalesce(
                func.sum(
                    case(
                        (Delivery.status.in_(["picked_up", "in_transit", "delivery_attempted"]), 1),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(func.sum(case((Delivery.status == "completed", 1), else_=0)), 0),
            func.coalesce(func.sum(case((Delivery.status == "failed", 1), else_=0)), 0),
        )
    ).one()

    payment_row = db.execute(
        select(
            func.count(Payment.id),
            func.coalesce(
                func.sum(
                    case(
                        (
                            Payment.status.in_(
                                ["captured", "refund_pending", "partially_refunded", "refunded"]
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(case((Payment.needs_reconciliation.is_(True), 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            Payment.status.in_(
                                ["captured", "refund_pending", "partially_refunded", "refunded"]
                            ),
                            Payment.amount,
                        ),
                        else_=Decimal("0.00"),
                    )
                ),
                Decimal("0.00"),
            ),
        )
    ).one()

    refund_row = db.execute(
        select(
            func.coalesce(
                func.sum(case((PaymentRefund.status == "pending", 1), else_=0)), 0
            ),
            func.coalesce(
                func.sum(
                    case(
                        (PaymentRefund.status == "processed", PaymentRefund.amount),
                        else_=Decimal("0.00"),
                    )
                ),
                Decimal("0.00"),
            ),
        )
    ).one()

    return AdminDashboardKPIsResponse(
        total_users=int(user_row[0] or 0),
        active_farmers=int(user_row[1] or 0),
        active_buyers=int(user_row[2] or 0),
        active_transporters=int(tp_row[0] or 0),
        pending_transporter_verification=int(tp_row[1] or 0),
        pending_farmer_verification=int(user_row[3] or 0),
        total_crop_listings=int(crop_row[0] or 0),
        active_crop_listings=int(crop_row[1] or 0),
        pending_moderation_cases=int(crop_row[2] or 0),
        total_orders=int(order_row[0] or 0),
        orders_awaiting_fulfilment=int(order_row[1] or 0),
        completed_orders=int(order_row[2] or 0),
        cancelled_orders=int(order_row[3] or 0),
        total_bids=int(bid_row[0] or 0),
        accepted_bids=int(bid_row[1] or 0),
        total_deliveries=int(delivery_row[0] or 0),
        deliveries_in_transit=int(delivery_row[1] or 0),
        completed_deliveries=int(delivery_row[2] or 0),
        failed_deliveries=int(delivery_row[3] or 0),
        total_payments=int(payment_row[0] or 0),
        captured_payments=int(payment_row[1] or 0),
        pending_refunds=int(refund_row[0] or 0),
        reconciliation_required_payments=int(payment_row[2] or 0),
        total_order_value=Decimal(order_row[4] or 0),
        completed_order_value=Decimal(order_row[5] or 0),
        captured_payment_value=Decimal(payment_row[3] or 0),
        refunded_value=Decimal(refund_row[1] or 0),
    )


def get_admin_analytics(db: Session, *, days: int = 30) -> AdminAnalyticsResponse:
    cutoff = utc_now() - timedelta(days=days)
    user_day = func.date(User.created_at)
    reg_rows = db.execute(
        select(
            user_day,
            func.count(User.id),
            func.coalesce(func.sum(case((User.role == "farmer", 1), else_=0)), 0),
            func.coalesce(func.sum(case((User.role == "buyer", 1), else_=0)), 0),
            func.coalesce(func.sum(case((User.role == "transporter", 1), else_=0)), 0),
        )
        .where(User.created_at >= cutoff)
        .group_by(user_day)
        .order_by(user_day)
    ).all()

    user_trend = [
        DateCountValuePoint(date=_to_date_str(r[0]), count=int(r[1] or 0))
        for r in reg_rows
    ]
    growth_series = [
        FarmerBuyerGrowthPoint(
            date=_to_date_str(r[0]),
            farmers=int(r[2] or 0),
            buyers=int(r[3] or 0),
            transporters=int(r[4] or 0),
        )
        for r in reg_rows
    ]

    cat_rows = db.execute(
        select(
            CropListing.category,
            func.count(CropListing.id),
            func.coalesce(func.sum(CropListing.quantity), Decimal("0.000")),
        )
        .group_by(CropListing.category)
        .order_by(func.count(CropListing.id).desc())
    ).all()
    crop_cat_dist = [
        LabelCountPoint(label=str(r[0]), count=int(r[1] or 0), value=Decimal(r[2] or 0))
        for r in cat_rows
    ]

    crop_status_rows = db.execute(
        select(CropListing.status, func.count(CropListing.id))
        .group_by(CropListing.status)
        .order_by(func.count(CropListing.id).desc())
    ).all()
    crop_status_dist = [
        LabelCountPoint(label=str(r[0]), count=int(r[1] or 0)) for r in crop_status_rows
    ]

    order_day = func.date(Order.created_at)
    order_rows = db.execute(
        select(
            order_day,
            func.count(Order.id),
            func.coalesce(func.sum(Order.total_amount), Decimal("0.00")),
            func.coalesce(func.sum(case((Order.status == "completed", 1), else_=0)), 0),
            func.coalesce(func.sum(case((Order.status == "cancelled", 1), else_=0)), 0),
        )
        .where(Order.created_at >= cutoff)
        .group_by(order_day)
        .order_by(order_day)
    ).all()
    orders_over_time = [
        DateCountValuePoint(
            date=_to_date_str(r[0]),
            count=int(r[1] or 0),
            value=Decimal(r[2] or 0),
        )
        for r in order_rows
    ]
    order_outcomes = [
        OrderOutcomePoint(
            date=_to_date_str(r[0]),
            completed=int(r[3] or 0),
            cancelled=int(r[4] or 0),
            active=max(0, int(r[1] or 0) - int(r[3] or 0) - int(r[4] or 0)),
        )
        for r in order_rows
    ]

    bid_day = func.date(Bid.created_at)
    bid_rows = db.execute(
        select(
            bid_day,
            func.coalesce(func.sum(case((Bid.status == "accepted", 1), else_=0)), 0),
            func.coalesce(
                func.sum(case((Bid.status == "accepted", Bid.total_amount), else_=Decimal("0.00"))),
                Decimal("0.00"),
            ),
        )
        .where(Bid.created_at >= cutoff)
        .group_by(bid_day)
        .order_by(bid_day)
    ).all()
    bid_acceptance_trend = [
        DateCountValuePoint(
            date=_to_date_str(r[0]),
            count=int(r[1] or 0),
            value=Decimal(r[2] or 0),
        )
        for r in bid_rows
    ]

    del_rows = db.execute(
        select(Delivery.status, func.count(Delivery.id))
        .group_by(Delivery.status)
        .order_by(func.count(Delivery.id).desc())
    ).all()
    del_dist = [LabelCountPoint(label=str(r[0]), count=int(r[1] or 0)) for r in del_rows]

    pay_rows = db.execute(
        select(
            Payment.status,
            func.count(Payment.id),
            func.coalesce(func.sum(Payment.amount), Decimal("0.00")),
        )
        .group_by(Payment.status)
        .order_by(func.count(Payment.id).desc())
    ).all()
    pay_dist = [
        LabelCountPoint(label=str(r[0]), count=int(r[1] or 0), value=Decimal(r[2] or 0))
        for r in pay_rows
    ]

    kpis = get_admin_dashboard_kpis(db)
    return AdminAnalyticsResponse(
        user_registration_trend=user_trend,
        farmer_buyer_growth=growth_series,
        crop_category_distribution=crop_cat_dist,
        crop_status_distribution=crop_status_dist,
        orders_over_time=orders_over_time,
        order_completion_vs_cancellation=order_outcomes,
        bid_acceptance_trend=bid_acceptance_trend,
        delivery_status_distribution=del_dist,
        payment_status_distribution=pay_dist,
        financial_summary=AdminFinancialSummary(
            transaction_count=kpis.total_orders,
            total_order_value=kpis.total_order_value,
            captured_payment_value=kpis.captured_payment_value,
            refunded_value=kpis.refunded_value,
            disclaimer=(
                "Gross order value reflects buyer-farmer order totals only. "
                "MandiMitra does not calculate platform revenue or commission yet."
            ),
        ),
    )


# ---------------------------------------------------------------------------
# 2. User Management (RBAC, Self-Lockout & Last-Admin Protection)
# ---------------------------------------------------------------------------


def list_users(
    db: Session,
    *,
    search: str | None = None,
    role: str | None = None,
    is_active: bool | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    page: int = 1,
    page_size: int = 15,
) -> PaginatedResponse[AdminUserSummaryResponse]:
    conditions: list[Any] = []
    if cleaned := _clean_opt(search):
        pattern = f"%{cleaned}%"
        conditions.append(
            or_(
                User.full_name.ilike(pattern),
                User.phone.ilike(pattern),
                User.email.ilike(pattern),
            )
        )
    if role and role in ("farmer", "buyer", "transporter", "admin"):
        conditions.append(User.role == role)
    if is_active is not None:
        conditions.append(User.is_active.is_(is_active))
    start_dt, end_dt = _date_bounds(from_date, to_date)
    if start_dt:
        conditions.append(User.created_at >= start_dt)
    if end_dt:
        conditions.append(User.created_at <= end_dt)

    total = int(db.scalar(select(func.count(User.id)).where(*conditions)) or 0)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    rows = db.scalars(
        select(User)
        .where(*conditions)
        .order_by(User.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse[AdminUserSummaryResponse](
        items=[AdminUserSummaryResponse.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_user_detail(db: Session, *, user_id: UUID) -> AdminUserDetailResponse:
    user = db.scalar(
        select(User)
        .options(
            joinedload(User.farmer_profile),
            joinedload(User.buyer_profile),
            joinedload(User.transporter_profile),
        )
        .where(User.id == user_id)
    )
    if user is None:
        raise AppException(
            detail="User not found.", code="USER_NOT_FOUND", status_code=status.HTTP_404_NOT_FOUND
        )

    listings_count = int(
        db.scalar(select(func.count(CropListing.id)).where(CropListing.farmer_id == user.id)) or 0
    )
    bids_count = int(db.scalar(select(func.count(Bid.id)).where(Bid.buyer_id == user.id)) or 0)
    orders_buyer = int(
        db.scalar(select(func.count(Order.id)).where(Order.buyer_id == user.id)) or 0
    )
    orders_farmer = int(
        db.scalar(select(func.count(Order.id)).where(Order.farmer_id == user.id)) or 0
    )
    deliveries_count = int(
        db.scalar(
            select(func.count(Delivery.id)).where(
                or_(
                    Delivery.buyer_id == user.id,
                    Delivery.farmer_id == user.id,
                    Delivery.transporter_id == user.id,
                )
            )
        )
        or 0
    )
    payments_count = int(
        db.scalar(select(func.count(Payment.id)).where(Payment.buyer_id == user.id)) or 0
    )
    active_sessions = int(
        db.scalar(
            select(func.count(RefreshToken.id)).where(
                RefreshToken.user_id == user.id,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > utc_now(),
            )
        )
        or 0
    )

    recent_listings_rows = db.scalars(
        select(CropListing)
        .where(CropListing.farmer_id == user.id)
        .order_by(CropListing.created_at.desc())
        .limit(5)
    ).all()

    recent_orders_rows = db.scalars(
        select(Order)
        .where(or_(Order.buyer_id == user.id, Order.farmer_id == user.id))
        .order_by(Order.created_at.desc())
        .limit(5)
    ).all()

    audit_rows = db.scalars(
        select(AdminAuditLog)
        .where(
            or_(
                AdminAuditLog.target_id == user.id,
                AdminAuditLog.admin_id == user.id,
            )
        )
        .order_by(AdminAuditLog.created_at.desc())
        .limit(10)
    ).all()

    farmer_profile = None
    if user.farmer_profile is not None:
        farmer_profile = {
            "farm_size_acres": str(user.farmer_profile.farm_size_acres)
            if user.farmer_profile.farm_size_acres is not None
            else None,
            "primary_crops": user.farmer_profile.primary_crops,
            "fpo_name": user.farmer_profile.fpo_name,
        }

    buyer_profile = None
    if user.buyer_profile is not None:
        buyer_profile = {
            "business_name": user.buyer_profile.business_name,
            "business_type": user.buyer_profile.business_type,
            "gst_number": user.buyer_profile.gst_number,
            "mandi_license_no": user.buyer_profile.mandi_license_no,
            "preferred_categories": user.buyer_profile.preferred_categories,
        }

    transporter_profile = None
    if user.transporter_profile is not None:
        transporter_profile = {
            "transport_business_name": user.transporter_profile.transport_business_name,
            "vehicle_type": user.transporter_profile.vehicle_type,
            "vehicle_registration_ref": user.transporter_profile.vehicle_registration_ref,
            "service_regions": user.transporter_profile.service_regions,
            "availability_status": user.transporter_profile.availability_status,
            "account_status": user.transporter_profile.account_status,
            "verified_at": user.transporter_profile.verified_at.isoformat()
            if user.transporter_profile.verified_at
            else None,
        }

    return AdminUserDetailResponse(
        user=AdminUserSummaryResponse.model_validate(user),
        farmer_profile=farmer_profile,
        buyer_profile=buyer_profile,
        transporter_profile=transporter_profile,
        activity=AdminUserActivitySummary(
            listings_count=listings_count,
            bids_count=bids_count,
            orders_as_buyer_count=orders_buyer,
            orders_as_farmer_count=orders_farmer,
            deliveries_count=deliveries_count,
            payments_count=payments_count,
            active_refresh_sessions=active_sessions,
        ),
        recent_listings=[
            AdminLinkedCropPreview(
                id=c.id,
                crop_name=c.crop_name,
                category=c.category,
                quantity=c.quantity,
                unit=c.unit,
                status=c.status,
                moderation_status=c.moderation_status,
                created_at=c.created_at,
            )
            for c in recent_listings_rows
        ],
        recent_orders=[
            AdminLinkedOrderPreview(
                id=o.id,
                order_number=o.order_number,
                crop_name=o.crop_name,
                total_amount=o.total_amount,
                status=o.status,
                payment_status=o.payment_status,
                created_at=o.created_at,
            )
            for o in recent_orders_rows
        ],
        recent_audit_logs=_build_audit_log_items(db, list(audit_rows)),
    )


def update_user_account_status(
    db: Session,
    *,
    admin: User,
    target_user_id: UUID,
    payload: AdminUserStatusUpdateRequest,
) -> AdminUserSummaryResponse:
    target_role = db.scalar(select(User.role).where(User.id == target_user_id))
    if target_role is None:
        raise AppException(
            detail="User not found.", code="USER_NOT_FOUND", status_code=status.HTTP_404_NOT_FOUND
        )

    if target_role == "admin":
        locked_admins = list(
            db.scalars(
                select(User)
                .where(User.role == "admin")
                .order_by(User.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            ).all()
        )
        target = next((u for u in locked_admins if u.id == target_user_id), None)
        if target is None:
            raise AppException(
                detail="User not found.", code="USER_NOT_FOUND", status_code=status.HTTP_404_NOT_FOUND
            )
    else:
        target = db.scalar(
            select(User)
            .where(User.id == target_user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if target is None:
            raise AppException(
                detail="User not found.", code="USER_NOT_FOUND", status_code=status.HTTP_404_NOT_FOUND
            )

    will_activate = payload.action in ("activate", "reactivate")
    if target.id == admin.id and not will_activate:
        raise AppException(
            detail="Administrators cannot deactivate or suspend their own active account.",
            code="SELF_MODIFICATION_FORBIDDEN",
            status_code=status.HTTP_409_CONFLICT,
        )

    if target.role == "admin" and not will_activate:
        other_active_admins = sum(
            1 for u in locked_admins if u.is_active and u.id != target.id
        )
        if other_active_admins == 0:
            raise AppException(
                detail="Cannot deactivate or suspend the last remaining active administrator.",
                code="LAST_ADMIN_LOCKED",
                status_code=status.HTTP_409_CONFLICT,
            )

    prev_active = target.is_active
    target.is_active = will_activate
    if target.role == "transporter":
        tp = db.scalar(
            select(TransporterProfile)
            .where(TransporterProfile.user_id == target.id)
            .with_for_update()
        )
        if tp is not None:
            tp.account_status = (
                "active"
                if will_activate
                else ("suspended" if payload.action == "suspend" else "inactive")
            )
            if will_activate and tp.verified_at is None:
                tp.verified_at = utc_now()
            db.add(tp)

    if not will_activate:
        auth_service.revoke_all_user_refresh_tokens(
            db, target.id, reason=f"admin_{payload.action}", commit=False
        )

    db.add(target)
    audit_service.record_admin_audit(
        db,
        admin_id=admin.id,
        action=f"user_{payload.action}",
        target_type="user",
        target_id=target.id,
        details={
            "target_role": target.role,
            "previous_is_active": prev_active,
            "new_is_active": target.is_active,
            "reason": payload.reason.strip(),
        },
    )
    notification_service.create_notification(
        db,
        user_id=target.id,
        notif_type="account_status",
        title=f"Account {payload.action}d by platform operations",
        message=payload.reason.strip(),
        reference_type="user",
        reference_id=target.id,
    )
    db.commit()
    db.refresh(target)
    return AdminUserSummaryResponse.model_validate(target)


# ---------------------------------------------------------------------------
# 3. Farmer Verification & Management
# ---------------------------------------------------------------------------


def list_farmers(
    db: Session,
    *,
    search: str | None = None,
    status_filter: str | None = None,
    page: int = 1,
    page_size: int = 15,
) -> PaginatedResponse[AdminFarmerSummaryResponse]:
    conditions: list[Any] = [User.role == "farmer"]
    if cleaned := _clean_opt(search):
        pattern = f"%{cleaned}%"
        conditions.append(
            or_(
                User.full_name.ilike(pattern),
                User.phone.ilike(pattern),
                User.district.ilike(pattern),
            )
        )
    if status_filter == "suspended":
        conditions.append(User.is_active.is_(False))
    elif status_filter in ("pending", "verified", "rejected"):
        conditions.append(User.is_active.is_(True))
        conditions.append(User.verification_status == status_filter)

    total = int(db.scalar(select(func.count(User.id)).where(*conditions)) or 0)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    users = db.scalars(
        select(User)
        .options(joinedload(User.farmer_profile))
        .where(*conditions)
        .order_by(User.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    farmer_ids = [u.id for u in users]
    crop_counts: dict[UUID, int] = {}
    order_counts: dict[UUID, int] = {}
    if farmer_ids:
        for fid, cnt in db.execute(
            select(CropListing.farmer_id, func.count(CropListing.id))
            .where(CropListing.farmer_id.in_(farmer_ids))
            .group_by(CropListing.farmer_id)
        ).all():
            crop_counts[fid] = int(cnt or 0)
        for fid, cnt in db.execute(
            select(Order.farmer_id, func.count(Order.id))
            .where(Order.farmer_id.in_(farmer_ids))
            .group_by(Order.farmer_id)
        ).all():
            if fid:
                order_counts[fid] = int(cnt or 0)

    items = [
        AdminFarmerSummaryResponse(
            user_id=u.id,
            full_name=u.full_name,
            phone=u.phone,
            email=u.email,
            state=u.state,
            district=u.district,
            village_or_city=u.village_or_city,
            farm_size_acres=u.farmer_profile.farm_size_acres if u.farmer_profile else None,
            fpo_name=u.farmer_profile.fpo_name if u.farmer_profile else None,
            primary_crops=list(u.farmer_profile.primary_crops) if u.farmer_profile else [],
            verification_status=u.verification_status,  # type: ignore[arg-type]
            is_active=u.is_active,
            effective_status=(
                "suspended" if not u.is_active else u.verification_status  # type: ignore[arg-type]
            ),
            crop_listing_count=crop_counts.get(u.id, 0),
            order_count=order_counts.get(u.id, 0),
            created_at=u.created_at,
        )
        for u in users
    ]
    return PaginatedResponse[AdminFarmerSummaryResponse](
        items=items, total=total, page=page, page_size=page_size, total_pages=total_pages
    )


def moderate_farmer_verification(
    db: Session,
    *,
    admin: User,
    farmer_id: UUID,
    action: str,
    reason: str | None = None,
) -> AdminFarmerSummaryResponse:
    farmer = db.scalar(
        select(User)
        .where(User.id == farmer_id, User.role == "farmer")
        .with_for_update()
    )
    if farmer is None:
        raise AppException(
            detail="Farmer account not found.",
            code="FARMER_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    prev_ver = farmer.verification_status
    prev_active = farmer.is_active

    if action == "verify":
        farmer.verification_status = "verified"
        farmer.is_active = True
        msg = "Your farmer profile verification has been approved."
    elif action == "reject":
        farmer.verification_status = "rejected"
        msg = reason.strip() if reason else "Farmer verification was rejected."
    elif action == "suspend":
        farmer.is_active = False
        auth_service.revoke_all_user_refresh_tokens(
            db, farmer.id, reason="admin_suspend_farmer", commit=False
        )
        msg = reason.strip() if reason else "Farmer account suspended by admin."
    elif action == "reactivate":
        farmer.is_active = True
        msg = reason.strip() if reason else "Farmer account reactivated by admin."
    else:
        raise AppException(
            detail="Invalid farmer moderation action.",
            code="INVALID_ACTION",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    db.add(farmer)
    audit_service.record_admin_audit(
        db,
        admin_id=admin.id,
        action=f"farmer_{action}",
        target_type="farmer",
        target_id=farmer.id,
        details={
            "previous_verification_status": prev_ver,
            "new_verification_status": farmer.verification_status,
            "previous_is_active": prev_active,
            "new_is_active": farmer.is_active,
            "reason": _clean_opt(reason),
        },
    )
    notification_service.create_notification(
        db,
        user_id=farmer.id,
        notif_type="verification",
        title=f"Farmer account update: {action.title()}",
        message=msg,
        reference_type="user",
        reference_id=farmer.id,
    )
    db.commit()
    db.refresh(farmer)
    farmer_profile = db.scalar(
        select(FarmerProfile).where(FarmerProfile.user_id == farmer.id)
    )

    crop_cnt = int(
        db.scalar(select(func.count(CropListing.id)).where(CropListing.farmer_id == farmer.id))
        or 0
    )
    ord_cnt = int(
        db.scalar(select(func.count(Order.id)).where(Order.farmer_id == farmer.id)) or 0
    )
    return AdminFarmerSummaryResponse(
        user_id=farmer.id,
        full_name=farmer.full_name,
        phone=farmer.phone,
        email=farmer.email,
        state=farmer.state,
        district=farmer.district,
        village_or_city=farmer.village_or_city,
        farm_size_acres=farmer_profile.farm_size_acres if farmer_profile else None,
        fpo_name=farmer_profile.fpo_name if farmer_profile else None,
        primary_crops=list(farmer_profile.primary_crops) if farmer_profile else [],
        verification_status=farmer.verification_status,  # type: ignore[arg-type]
        is_active=farmer.is_active,
        effective_status=(
            "suspended" if not farmer.is_active else farmer.verification_status  # type: ignore[arg-type]
        ),
        crop_listing_count=crop_cnt,
        order_count=ord_cnt,
        created_at=farmer.created_at,
    )


# ---------------------------------------------------------------------------
# 4. Buyer Management
# ---------------------------------------------------------------------------


def _build_buyer_summaries(
    db: Session, buyers: list[User]
) -> list[AdminBuyerSummaryResponse]:
    buyer_ids = [b.id for b in buyers]
    bid_counts: dict[UUID, int] = {}
    order_stats: dict[UUID, tuple[int, int, int]] = {}
    if buyer_ids:
        for bid_uid, cnt in db.execute(
            select(Bid.buyer_id, func.count(Bid.id))
            .where(Bid.buyer_id.in_(buyer_ids))
            .group_by(Bid.buyer_id)
        ).all():
            bid_counts[bid_uid] = int(cnt or 0)
        for b_uid, tot, comp, canc in db.execute(
            select(
                Order.buyer_id,
                func.count(Order.id),
                func.coalesce(func.sum(case((Order.status == "completed", 1), else_=0)), 0),
                func.coalesce(func.sum(case((Order.status == "cancelled", 1), else_=0)), 0),
            )
            .where(Order.buyer_id.in_(buyer_ids))
            .group_by(Order.buyer_id)
        ).all():
            order_stats[b_uid] = (int(tot or 0), int(comp or 0), int(canc or 0))

    items: list[AdminBuyerSummaryResponse] = []
    for u in buyers:
        tot, comp, canc = order_stats.get(u.id, (0, 0, 0))
        items.append(
            AdminBuyerSummaryResponse(
                user_id=u.id,
                full_name=u.full_name,
                phone=u.phone,
                email=u.email,
                state=u.state,
                district=u.district,
                business_name=u.buyer_profile.business_name if u.buyer_profile else None,
                business_type=u.buyer_profile.business_type if u.buyer_profile else None,
                gst_number=u.buyer_profile.gst_number if u.buyer_profile else None,
                mandi_license_no=u.buyer_profile.mandi_license_no if u.buyer_profile else None,
                preferred_categories=list(u.buyer_profile.preferred_categories)
                if u.buyer_profile
                else [],
                verification_status=u.verification_status,  # type: ignore[arg-type]
                is_active=u.is_active,
                bids_count=bid_counts.get(u.id, 0),
                orders_placed_count=tot,
                completed_orders_count=comp,
                cancelled_orders_count=canc,
                created_at=u.created_at,
            )
        )
    return items


def list_buyers(
    db: Session,
    *,
    search: str | None = None,
    is_active: bool | None = None,
    page: int = 1,
    page_size: int = 15,
) -> PaginatedResponse[AdminBuyerSummaryResponse]:
    conditions: list[Any] = [User.role == "buyer"]
    if cleaned := _clean_opt(search):
        pattern = f"%{cleaned}%"
        conditions.append(
            or_(
                User.full_name.ilike(pattern),
                User.phone.ilike(pattern),
                User.district.ilike(pattern),
            )
        )
    if is_active is not None:
        conditions.append(User.is_active.is_(is_active))

    total = int(db.scalar(select(func.count(User.id)).where(*conditions)) or 0)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    users = db.scalars(
        select(User)
        .options(joinedload(User.buyer_profile))
        .where(*conditions)
        .order_by(User.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse[AdminBuyerSummaryResponse](
        items=_build_buyer_summaries(db, list(users)),
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_buyer_detail(db: Session, *, buyer_id: UUID) -> AdminBuyerDetailResponse:
    buyer = db.scalar(
        select(User)
        .options(joinedload(User.buyer_profile))
        .where(User.id == buyer_id, User.role == "buyer")
    )
    if buyer is None:
        raise AppException(
            detail="Buyer account not found.",
            code="BUYER_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    summary = _build_buyer_summaries(db, [buyer])[0]
    recent_bids = db.scalars(
        select(Bid)
        .options(joinedload(Bid.listing))
        .where(Bid.buyer_id == buyer.id)
        .order_by(Bid.created_at.desc())
        .limit(8)
    ).all()
    recent_orders = db.scalars(
        select(Order)
        .where(Order.buyer_id == buyer.id)
        .order_by(Order.created_at.desc())
        .limit(8)
    ).all()

    return AdminBuyerDetailResponse(
        buyer=summary,
        recent_bids=[
            AdminBuyerBidPreview(
                id=b.id,
                crop_name=b.listing.crop_name if b.listing else "Group Pool",
                offered_price_per_unit=b.offered_price_per_unit,
                quantity_requested=b.quantity_requested,
                total_amount=b.total_amount,
                status=b.status,
                created_at=b.created_at,
            )
            for b in recent_bids
        ],
        recent_orders=[
            AdminLinkedOrderPreview(
                id=o.id,
                order_number=o.order_number,
                crop_name=o.crop_name,
                total_amount=o.total_amount,
                status=o.status,
                payment_status=o.payment_status,
                created_at=o.created_at,
            )
            for o in recent_orders
        ],
    )


# ---------------------------------------------------------------------------
# 5. Crop Listing Moderation (Respects Phase 4.1 Archive Protections)
# ---------------------------------------------------------------------------


def _to_crop_summary(crop: CropListing) -> AdminCropSummaryResponse:
    return AdminCropSummaryResponse(
        id=crop.id,
        farmer_id=crop.farmer_id,
        farmer_name=crop.farmer.full_name if crop.farmer else "Farmer",
        farmer_district=crop.farmer.district if crop.farmer else crop.district,
        farmer_state=crop.farmer.state if crop.farmer else crop.state,
        crop_name=crop.crop_name,
        category=crop.category,
        variety=crop.variety,
        quantity=crop.quantity,
        initial_quantity=crop.initial_quantity,
        unit=crop.unit,
        min_price_per_unit=crop.min_price_per_unit,
        quality_grade=crop.quality_grade,
        status=crop.status,
        archive_reason=crop.archive_reason,
        archived_at=crop.archived_at,
        moderation_status=crop.moderation_status,  # type: ignore[arg-type]
        moderation_note=crop.moderation_note,
        moderated_at=crop.moderated_at,
        moderated_by_id=crop.moderated_by_id,
        created_at=crop.created_at,
    )


def list_crops(
    db: Session,
    *,
    search: str | None = None,
    category: str | None = None,
    farmer_id: UUID | None = None,
    location: str | None = None,
    status_filter: str | None = None,
    moderation_status: str | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    page: int = 1,
    page_size: int = 15,
) -> PaginatedResponse[AdminCropSummaryResponse]:
    conditions: list[Any] = []
    if cleaned := _clean_opt(search):
        pattern = f"%{cleaned}%"
        conditions.append(
            or_(
                CropListing.crop_name.ilike(pattern),
                CropListing.variety.ilike(pattern),
                CropListing.district.ilike(pattern),
            )
        )
    if category and category != "all":
        conditions.append(CropListing.category == category.strip())
    if farmer_id:
        conditions.append(CropListing.farmer_id == farmer_id)
    if loc := _clean_opt(location):
        loc_pat = f"%{loc}%"
        conditions.append(
            or_(CropListing.district.ilike(loc_pat), CropListing.state.ilike(loc_pat))
        )
    if status_filter and status_filter != "all":
        conditions.append(CropListing.status == status_filter)
    if moderation_status and moderation_status != "all":
        conditions.append(CropListing.moderation_status == moderation_status)
    start_dt, end_dt = _date_bounds(from_date, to_date)
    if start_dt:
        conditions.append(CropListing.created_at >= start_dt)
    if end_dt:
        conditions.append(CropListing.created_at <= end_dt)

    total = int(db.scalar(select(func.count(CropListing.id)).where(*conditions)) or 0)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    rows = db.scalars(
        select(CropListing)
        .options(joinedload(CropListing.farmer))
        .where(*conditions)
        .order_by(CropListing.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse[AdminCropSummaryResponse](
        items=[_to_crop_summary(c) for c in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_crop_detail(db: Session, *, crop_id: UUID) -> AdminCropDetailResponse:
    crop = db.scalar(
        select(CropListing)
        .options(joinedload(CropListing.farmer))
        .where(CropListing.id == crop_id)
    )
    if crop is None:
        raise AppException(
            detail="Crop listing not found.",
            code="CROP_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    bids_count = int(db.scalar(select(func.count(Bid.id)).where(Bid.listing_id == crop.id)) or 0)
    orders_count = int(
        db.scalar(select(func.count(Order.id)).where(Order.listing_id == crop.id)) or 0
    )
    audit_rows = db.scalars(
        select(AdminAuditLog)
        .where(
            AdminAuditLog.target_type == "crop_listing",
            AdminAuditLog.target_id == crop.id,
        )
        .order_by(AdminAuditLog.created_at.desc())
        .limit(20)
    ).all()

    return AdminCropDetailResponse(
        crop=_to_crop_summary(crop),
        farmer_verification_status=crop.farmer.verification_status if crop.farmer else "pending",
        farmer_is_active=crop.farmer.is_active if crop.farmer else False,
        has_historical_relations=crop_service._has_any_relations(db, crop.id),
        bids_count=bids_count,
        orders_count=orders_count,
        moderation_history=_build_audit_log_items(db, list(audit_rows)),
    )


def moderate_crop_listing(
    db: Session,
    *,
    admin: User,
    crop_id: UUID,
    payload: AdminCropModerationRequest,
) -> AdminCropDetailResponse:
    crop = crop_service.lock_crop_for_transaction(db, crop_id)
    prev_status = crop.status
    prev_mod = crop.moderation_status
    reason = payload.reason.strip()
    now = utc_now()

    if payload.action == "flag":
        crop.moderation_status = "flagged"
        crop.moderation_note = reason
        crop.moderated_at = now
        crop.moderated_by_id = admin.id
    elif payload.action == "under_review":
        crop.moderation_status = "under_review"
        crop.moderation_note = reason
        crop.moderated_at = now
        crop.moderated_by_id = admin.id
    elif payload.action == "clear":
        if crop.status == "archived" and crop.archive_reason == "admin_moderation":
            raise AppException(
                detail="Use restore action to review an admin-archived listing.",
                code="INVALID_MODERATION_ACTION",
                status_code=status.HTTP_409_CONFLICT,
            )
        crop.moderation_status = "clear"
        crop.moderation_note = reason
        crop.moderated_at = now
        crop.moderated_by_id = admin.id
    elif payload.action == "archive":
        if crop_service._has_active_relations(db, crop.id):
            raise AppException(
                detail="Cannot archive crop listing while active bids, orders, or pool commitments are in progress.",
                code="CROP_HAS_ACTIVE_RELATIONS",
                status_code=status.HTTP_409_CONFLICT,
            )
        crop.status = "archived"
        crop.archive_reason = (
            "historical_records"
            if crop_service._has_any_relations(db, crop.id)
            else "admin_moderation"
        )
        crop.archived_at = now
        crop.moderation_status = "archived_by_admin"
        crop.moderation_note = reason
        crop.moderated_at = now
        crop.moderated_by_id = admin.id
    elif payload.action == "restore":
        if crop.status != "archived":
            raise AppException(
                detail="Only archived crop listings can be restored.",
                code="INVALID_STATUS_TRANSITION",
                status_code=status.HTTP_409_CONFLICT,
            )
        if crop.archive_reason == "historical_records" or crop_service._has_any_relations(
            db, crop.id
        ):
            raise AppException(
                detail="Historical listings tied to bids, orders, or pool records cannot be restored.",
                code="HISTORICAL_LISTING_LOCKED",
                status_code=status.HTTP_409_CONFLICT,
            )
        if crop.quantity <= Decimal("0"):
            raise AppException(
                detail="Depleted crop listings with zero remaining quantity cannot be republished.",
                code="CROP_QUANTITY_DEPLETED",
                status_code=status.HTTP_409_CONFLICT,
            )
        if crop.archive_reason != "admin_moderation":
            raise AppException(
                detail="Farmer-initiated manual archives must be restored by the farmer.",
                code="MODERATE_RESTORE_FORBIDDEN",
                status_code=status.HTTP_409_CONFLICT,
            )
        crop.status = "draft"
        crop.archive_reason = None
        crop.archived_at = None
        crop.moderation_status = "clear"
        crop.moderation_note = reason
        crop.moderated_at = now
        crop.moderated_by_id = admin.id

    db.add(crop)
    audit_service.record_admin_audit(
        db,
        admin_id=admin.id,
        action=f"crop_{payload.action}",
        target_type="crop_listing",
        target_id=crop.id,
        details={
            "crop_name": crop.crop_name,
            "previous_status": prev_status,
            "new_status": crop.status,
            "previous_moderation_status": prev_mod,
            "new_moderation_status": crop.moderation_status,
            "archive_reason": crop.archive_reason,
            "reason": reason,
        },
    )
    notification_service.create_notification(
        db,
        user_id=crop.farmer_id,
        notif_type="listing_moderation",
        title=f"Listing moderation: {crop.crop_name}",
        message=f"Admin action '{payload.action}': {reason}",
        reference_type="crop_listing",
        reference_id=crop.id,
    )
    db.commit()
    return get_crop_detail(db, crop_id=crop.id)


# ---------------------------------------------------------------------------
# 6. Order & Bid Monitoring (Strict Read-Only Oversight)
# ---------------------------------------------------------------------------


def _attach_latest_deliveries(
    db: Session, order_ids: list[UUID]
) -> dict[UUID, Delivery]:
    latest: dict[UUID, Delivery] = {}
    if not order_ids:
        return latest
    rows = db.scalars(
        select(Delivery)
        .where(Delivery.order_id.in_(order_ids))
        .order_by(Delivery.created_at.desc())
    ).all()
    for d in rows:
        if d.order_id not in latest or d.is_active_attempt:
            latest[d.order_id] = d
    return latest


def list_orders(
    db: Session,
    *,
    search: str | None = None,
    order_status: str | None = None,
    payment_status: str | None = None,
    delivery_method: str | None = None,
    delivery_status: str | None = None,
    buyer_id: UUID | None = None,
    farmer_id: UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    page: int = 1,
    page_size: int = 15,
) -> PaginatedResponse[AdminOrderSummaryResponse]:
    conditions: list[Any] = []
    if cleaned := _clean_opt(search):
        pat = f"%{cleaned}%"
        conditions.append(
            or_(Order.order_number.ilike(pat), Order.crop_name.ilike(pat))
        )
    if order_status and order_status != "all":
        conditions.append(Order.status == order_status)
    if payment_status and payment_status != "all":
        conditions.append(Order.payment_status == payment_status)
    if buyer_id:
        conditions.append(Order.buyer_id == buyer_id)
    if farmer_id:
        conditions.append(Order.farmer_id == farmer_id)
    if (delivery_method and delivery_method != "all") or (
        delivery_status and delivery_status != "all"
    ):
        del_sub = select(Delivery.order_id).where(Delivery.order_id == Order.id)
        if delivery_method and delivery_method != "all":
            del_sub = del_sub.where(Delivery.delivery_method == delivery_method)
        if delivery_status and delivery_status != "all":
            del_sub = del_sub.where(Delivery.status == delivery_status)
        conditions.append(del_sub.exists())

    start_dt, end_dt = _date_bounds(from_date, to_date)
    if start_dt:
        conditions.append(Order.created_at >= start_dt)
    if end_dt:
        conditions.append(Order.created_at <= end_dt)

    total = int(db.scalar(select(func.count(Order.id)).where(*conditions)) or 0)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    rows = db.scalars(
        select(Order)
        .options(joinedload(Order.buyer), joinedload(Order.farmer))
        .where(*conditions)
        .order_by(Order.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    deliveries_map = _attach_latest_deliveries(db, [o.id for o in rows])
    items = []
    for o in rows:
        d = deliveries_map.get(o.id)
        items.append(
            AdminOrderSummaryResponse(
                id=o.id,
                order_number=o.order_number,
                buyer_id=o.buyer_id,
                buyer_name=o.buyer.full_name if o.buyer else "Buyer",
                farmer_id=o.farmer_id,
                farmer_name=o.farmer.full_name if o.farmer else None,
                crop_name=o.crop_name,
                crop_category=o.crop_category,
                quantity=o.quantity,
                unit=o.unit,
                agreed_price_per_unit=o.agreed_price_per_unit,
                total_amount=o.total_amount,
                status=o.status,
                payment_status=o.payment_status,
                delivery_method=d.delivery_method if d else None,
                delivery_status=d.status if d else None,
                delivery_reference=d.delivery_reference if d else None,
                created_at=o.created_at,
            )
        )
    return PaginatedResponse[AdminOrderSummaryResponse](
        items=items, total=total, page=page, page_size=page_size, total_pages=total_pages
    )


def get_order_detail(db: Session, *, order_id: UUID) -> AdminOrderDetailResponse:
    o = db.scalar(
        select(Order)
        .options(
            joinedload(Order.buyer),
            joinedload(Order.farmer),
            joinedload(Order.history).joinedload(OrderHistory.actor),
        )
        .where(Order.id == order_id)
    )
    if o is None:
        raise AppException(
            detail="Order not found.", code="ORDER_NOT_FOUND", status_code=status.HTTP_404_NOT_FOUND
        )
    deliveries_map = _attach_latest_deliveries(db, [o.id])
    d = deliveries_map.get(o.id)
    summary = AdminOrderSummaryResponse(
        id=o.id,
        order_number=o.order_number,
        buyer_id=o.buyer_id,
        buyer_name=o.buyer.full_name if o.buyer else "Buyer",
        farmer_id=o.farmer_id,
        farmer_name=o.farmer.full_name if o.farmer else None,
        crop_name=o.crop_name,
        crop_category=o.crop_category,
        quantity=o.quantity,
        unit=o.unit,
        agreed_price_per_unit=o.agreed_price_per_unit,
        total_amount=o.total_amount,
        status=o.status,
        payment_status=o.payment_status,
        delivery_method=d.delivery_method if d else None,
        delivery_status=d.status if d else None,
        delivery_reference=d.delivery_reference if d else None,
        created_at=o.created_at,
    )
    sorted_history = sorted(o.history, key=lambda h: h.created_at)
    return AdminOrderDetailResponse(
        order=summary,
        delivery_address=o.delivery_address,
        delivery_district=o.delivery_district,
        delivery_state=o.delivery_state,
        logistics_notes=o.logistics_notes,
        inventory_deducted=o.inventory_deducted,
        inventory_restored=o.inventory_restored,
        cancellation_reason=o.cancellation_reason,
        confirmed_at=o.confirmed_at,
        completed_at=o.completed_at,
        cancelled_at=o.cancelled_at,
        history=[
            AdminOrderHistoryItem(
                id=h.id,
                actor_role=h.actor_role,
                actor_name=h.actor.full_name if h.actor else h.actor_role.title(),
                previous_status=h.previous_status,
                new_status=h.new_status,
                action=h.action,
                note=h.note,
                created_at=h.created_at,
            )
            for h in sorted_history
        ],
    )


def list_bids(
    db: Session,
    *,
    search: str | None = None,
    bid_status: str | None = None,
    page: int = 1,
    page_size: int = 15,
) -> PaginatedResponse[AdminBidSummaryResponse]:
    conditions: list[Any] = []
    if bid_status and bid_status != "all":
        conditions.append(Bid.status == bid_status)
    if cleaned := _clean_opt(search):
        pat = f"%{cleaned}%"
        conditions.append(
            or_(
                Bid.listing.has(CropListing.crop_name.ilike(pat)),
                Bid.buyer.has(User.full_name.ilike(pat)),
            )
        )

    total = int(db.scalar(select(func.count(Bid.id)).where(*conditions)) or 0)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    rows = db.scalars(
        select(Bid)
        .options(
            joinedload(Bid.buyer),
            joinedload(Bid.listing).joinedload(CropListing.farmer),
            joinedload(Bid.pool),
        )
        .where(*conditions)
        .order_by(Bid.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = [
        AdminBidSummaryResponse(
            id=b.id,
            target_type="listing" if b.listing_id else "pool",
            listing_id=b.listing_id,
            pool_id=b.pool_id,
            crop_name=(
                b.listing.crop_name
                if b.listing
                else (b.pool.crop_name if b.pool else "Produce")
            ),
            buyer_id=b.buyer_id,
            buyer_name=b.buyer.full_name if b.buyer else "Buyer",
            farmer_id=b.listing.farmer_id if b.listing else None,
            farmer_name=b.listing.farmer.full_name if b.listing and b.listing.farmer else None,
            offered_price_per_unit=b.offered_price_per_unit,
            quantity_requested=b.quantity_requested,
            total_amount=b.total_amount,
            status=b.status,
            last_actor_role=b.last_actor_role,
            created_at=b.created_at,
        )
        for b in rows
    ]
    return PaginatedResponse[AdminBidSummaryResponse](
        items=items, total=total, page=page, page_size=page_size, total_pages=total_pages
    )


def get_bid_detail(db: Session, *, bid_id: UUID) -> AdminBidDetailResponse:
    b = db.scalar(
        select(Bid)
        .options(
            joinedload(Bid.buyer),
            joinedload(Bid.listing).joinedload(CropListing.farmer),
            joinedload(Bid.pool),
            joinedload(Bid.order),
            joinedload(Bid.negotiations).joinedload(BidNegotiation.sender),
        )
        .where(Bid.id == bid_id)
    )
    if b is None:
        raise AppException(
            detail="Bid not found.", code="BID_NOT_FOUND", status_code=status.HTTP_404_NOT_FOUND
        )
    summary = AdminBidSummaryResponse(
        id=b.id,
        target_type="listing" if b.listing_id else "pool",
        listing_id=b.listing_id,
        pool_id=b.pool_id,
        crop_name=(
            b.listing.crop_name
            if b.listing
            else (b.pool.crop_name if b.pool else "Produce")
        ),
        buyer_id=b.buyer_id,
        buyer_name=b.buyer.full_name if b.buyer else "Buyer",
        farmer_id=b.listing.farmer_id if b.listing else None,
        farmer_name=b.listing.farmer.full_name if b.listing and b.listing.farmer else None,
        offered_price_per_unit=b.offered_price_per_unit,
        quantity_requested=b.quantity_requested,
        total_amount=b.total_amount,
        status=b.status,
        last_actor_role=b.last_actor_role,
        created_at=b.created_at,
    )
    sorted_negs = sorted(b.negotiations, key=lambda n: n.created_at)
    return AdminBidDetailResponse(
        bid=summary,
        message=b.message,
        expires_at=b.expires_at,
        order_id=b.order.id if b.order else None,
        order_number=b.order.order_number if b.order else None,
        negotiations=[
            AdminBidNegotiationItem(
                id=n.id,
                sender_role=n.sender_role,
                sender_name=n.sender.full_name if n.sender else n.sender_role.title(),
                action=n.action,
                proposed_price_per_unit=n.proposed_price_per_unit,
                proposed_quantity=n.proposed_quantity,
                note=n.note,
                created_at=n.created_at,
            )
            for n in sorted_negs
        ],
    )


# ---------------------------------------------------------------------------
# 7. Payment & Refund Monitoring (Reuses Phase 8 Payment Service)
# ---------------------------------------------------------------------------


def _build_payment_summaries(
    db: Session, payments: list[Payment]
) -> list[AdminPaymentSummaryResponse]:
    pay_ids = [p.id for p in payments]
    refund_totals: dict[UUID, Decimal] = {}
    refund_states: dict[UUID, set[str]] = {}
    if pay_ids:
        for pid, r_status, amt in db.execute(
            select(
                PaymentRefund.payment_id,
                PaymentRefund.status,
                func.coalesce(func.sum(PaymentRefund.amount), Decimal("0.00")),
            )
            .where(PaymentRefund.payment_id.in_(pay_ids))
            .group_by(PaymentRefund.payment_id, PaymentRefund.status)
        ).all():
            refund_states.setdefault(pid, set()).add(str(r_status))
            if r_status == "processed":
                refund_totals[pid] = refund_totals.get(pid, Decimal("0.00")) + Decimal(amt or 0)

    items = []
    for p in payments:
        states = refund_states.get(p.id, set())
        if "pending" in states:
            r_summary = "refund_pending"
        elif "processed" in states:
            r_summary = "partially_refunded" if p.status == "partially_refunded" else "refunded"
        elif "failed" in states:
            r_summary = "refund_failed"
        else:
            r_summary = "none"

        items.append(
            AdminPaymentSummaryResponse(
                id=p.id,
                payment_reference=p.payment_reference,
                order_id=p.order_id,
                order_number=p.order.order_number if p.order else "-",
                order_status=p.order.status if p.order else "unknown",
                buyer_id=p.buyer_id,
                buyer_name=p.buyer.full_name if p.buyer else "Buyer",
                provider=p.provider,
                amount=p.amount,
                amount_paise=p.amount_paise,
                currency=p.currency,
                status=p.status,
                payment_method=p.payment_method,
                is_primary_capture=p.is_primary_capture,
                needs_reconciliation=p.needs_reconciliation,
                reconciliation_reason=p.reconciliation_reason,
                refunded_amount=refund_totals.get(p.id, Decimal("0.00")),
                refund_status_summary=r_summary,
                gateway_signature_verified=p.gateway_signature_verified,
                captured_at=p.captured_at,
                created_at=p.created_at,
            )
        )
    return items


def list_payments(
    db: Session,
    *,
    search: str | None = None,
    payment_status: str | None = None,
    refund_status: str | None = None,
    reconciliation_only: bool = False,
    page: int = 1,
    page_size: int = 15,
) -> PaginatedResponse[AdminPaymentSummaryResponse]:
    conditions: list[Any] = []
    if cleaned := _clean_opt(search):
        pat = f"%{cleaned}%"
        conditions.append(
            or_(
                Payment.payment_reference.ilike(pat),
                Payment.order.has(Order.order_number.ilike(pat)),
                Payment.buyer.has(User.full_name.ilike(pat)),
            )
        )
    if payment_status and payment_status != "all":
        conditions.append(Payment.status == payment_status)
    if reconciliation_only:
        conditions.append(Payment.needs_reconciliation.is_(True))
    if refund_status and refund_status != "all":
        if refund_status == "none":
            conditions.append(~Payment.refunds.any())
        else:
            conditions.append(Payment.refunds.any(PaymentRefund.status == refund_status))

    total = int(db.scalar(select(func.count(Payment.id)).where(*conditions)) or 0)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    rows = db.scalars(
        select(Payment)
        .options(joinedload(Payment.order), joinedload(Payment.buyer))
        .where(*conditions)
        .order_by(Payment.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse[AdminPaymentSummaryResponse](
        items=_build_payment_summaries(db, list(rows)),
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_payment_detail(db: Session, *, payment_id: UUID) -> AdminPaymentDetailResponse:
    p = db.scalar(
        select(Payment)
        .options(
            joinedload(Payment.order),
            joinedload(Payment.buyer),
            joinedload(Payment.refunds),
        )
        .where(Payment.id == payment_id)
    )
    if p is None:
        raise AppException(
            detail="Payment record not found.",
            code="PAYMENT_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    summary = _build_payment_summaries(db, [p])[0]
    webhook_conds: list[Any] = []
    if p.gateway_payment_id:
        webhook_conds.append(PaymentWebhookEvent.gateway_payment_id == p.gateway_payment_id)
    if p.gateway_order_id:
        webhook_conds.append(PaymentWebhookEvent.gateway_order_id == p.gateway_order_id)

    webhooks: list[PaymentWebhookEvent] = []
    if webhook_conds:
        webhooks = list(
            db.scalars(
                select(PaymentWebhookEvent)
                .where(or_(*webhook_conds))
                .order_by(PaymentWebhookEvent.created_at.desc())
                .limit(20)
            ).all()
        )

    sorted_refunds = sorted(p.refunds, key=lambda r: r.created_at, reverse=True)
    return AdminPaymentDetailResponse(
        payment=summary,
        gateway_order_id=p.gateway_order_id,
        gateway_payment_id=p.gateway_payment_id,
        failure_code=p.failure_code,
        failure_reason=p.failure_reason,
        verified_at=p.verified_at,
        refunds=[
            AdminRefundSummaryItem(
                id=r.id,
                refund_reference=r.refund_reference,
                amount=r.amount,
                status=r.status,
                reason=r.reason,
                failure_reason=r.failure_reason,
                processed_at=r.processed_at,
                created_at=r.created_at,
            )
            for r in sorted_refunds
        ],
        webhook_events=[
            AdminWebhookSummaryItem(
                id=w.id,
                event_id=w.event_id,
                event_type=w.event_type,
                processing_status=w.processing_status,
                signature_verified=w.signature_verified,
                outcome_note=w.outcome_note,
                processed_at=w.processed_at,
                created_at=w.created_at,
            )
            for w in webhooks
        ],
    )


def initiate_admin_refund(
    db: Session,
    *,
    admin: User,
    payment_id: UUID,
    provider: PaymentProvider,
    payload: AdminRefundRequest,
    idempotency_key: str | None = None,
) -> PaymentRefundResponse:
    res = payment_service.initiate_refund(
        db,
        actor=admin,
        payment_id=payment_id,
        provider=provider,
        payload=CreateRefundRequest(amount=payload.amount, reason=payload.reason.strip()),
        header_idempotency_key=idempotency_key,
    )
    audit_service.record_admin_audit(
        db,
        admin_id=admin.id,
        action="admin_refund_initiated",
        target_type="payment",
        target_id=payment_id,
        details={
            "refund_reference": res.refund_reference,
            "amount": str(res.amount),
            "status": res.status,
            "reason": payload.reason.strip(),
        },
    )
    db.commit()
    return res


# ---------------------------------------------------------------------------
# 8. Admin Audit Log Viewer (Append-Only Reads)
# ---------------------------------------------------------------------------


def list_audit_logs(
    db: Session,
    *,
    action: str | None = None,
    target_type: str | None = None,
    outcome: str | None = None,
    search: str | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[AdminAuditLogResponse]:
    conditions: list[Any] = []
    if act := _clean_opt(action):
        conditions.append(AdminAuditLog.action.ilike(f"%{act}%"))
    if tt := _clean_opt(target_type):
        if tt != "all":
            conditions.append(AdminAuditLog.target_type == tt)
    if outcome and outcome in ("success", "failure"):
        conditions.append(AdminAuditLog.outcome == outcome)
    if s := _clean_opt(search):
        pat = f"%{s}%"
        conditions.append(
            or_(
                AdminAuditLog.action.ilike(pat),
                AdminAuditLog.request_id.ilike(pat),
                AdminAuditLog.admin.has(User.full_name.ilike(pat)),
            )
        )
    start_dt, end_dt = _date_bounds(from_date, to_date)
    if start_dt:
        conditions.append(AdminAuditLog.created_at >= start_dt)
    if end_dt:
        conditions.append(AdminAuditLog.created_at <= end_dt)

    total = int(db.scalar(select(func.count(AdminAuditLog.id)).where(*conditions)) or 0)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    rows = db.scalars(
        select(AdminAuditLog)
        .where(*conditions)
        .order_by(AdminAuditLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse[AdminAuditLogResponse](
        items=_build_audit_log_items(db, list(rows)),
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


# ---------------------------------------------------------------------------
# 9. Admin Reports & Safe CSV Export
# ---------------------------------------------------------------------------


def _query_report_rows(
    db: Session,
    *,
    report_type: AdminReportType,
    from_date: date | None,
    to_date: date | None,
    role: str | None,
    status_filter: str | None,
    page: int,
    page_size: int,
) -> tuple[list[str], list[dict[str, Any]], int]:
    start_dt, end_dt = _date_bounds(from_date, to_date)
    offset = (page - 1) * page_size

    if report_type == "users":
        conds: list[Any] = []
        if role and role != "all":
            conds.append(User.role == role)
        if status_filter == "active":
            conds.append(User.is_active.is_(True))
        elif status_filter == "inactive":
            conds.append(User.is_active.is_(False))
        if start_dt:
            conds.append(User.created_at >= start_dt)
        if end_dt:
            conds.append(User.created_at <= end_dt)
        total = int(db.scalar(select(func.count(User.id)).where(*conds)) or 0)
        rows_db = db.scalars(
            select(User).where(*conds).order_by(User.created_at.desc()).offset(offset).limit(page_size)
        ).all()
        cols = ["user_id", "full_name", "role", "state", "district", "verification_status", "is_active", "created_at"]
        rows = [
            {
                "user_id": str(u.id),
                "full_name": u.full_name,
                "role": u.role,
                "state": u.state,
                "district": u.district,
                "verification_status": u.verification_status,
                "is_active": u.is_active,
                "created_at": u.created_at.isoformat(),
            }
            for u in rows_db
        ]
        return cols, rows, total

    if report_type == "farmers":
        conds = [User.role == "farmer"]
        if status_filter == "suspended":
            conds.append(User.is_active.is_(False))
        elif status_filter and status_filter != "all":
            conds.append(User.verification_status == status_filter)
        if start_dt:
            conds.append(User.created_at >= start_dt)
        if end_dt:
            conds.append(User.created_at <= end_dt)
        total = int(db.scalar(select(func.count(User.id)).where(*conds)) or 0)
        farmers = db.scalars(
            select(User)
            .options(joinedload(User.farmer_profile))
            .where(*conds)
            .order_by(User.created_at.desc())
            .offset(offset)
            .limit(page_size)
        ).all()
        f_ids = [f.id for f in farmers]
        crops_map = (
            {
                fid: int(cnt or 0)
                for fid, cnt in db.execute(
                    select(CropListing.farmer_id, func.count(CropListing.id))
                    .where(CropListing.farmer_id.in_(f_ids))
                    .group_by(CropListing.farmer_id)
                ).all()
            }
            if f_ids
            else {}
        )
        cols = ["farmer_id", "full_name", "state", "district", "fpo_name", "verification_status", "is_active", "listings_count", "created_at"]
        rows = [
            {
                "farmer_id": str(f.id),
                "full_name": f.full_name,
                "state": f.state,
                "district": f.district,
                "fpo_name": f.farmer_profile.fpo_name if f.farmer_profile else "",
                "verification_status": f.verification_status,
                "is_active": f.is_active,
                "listings_count": crops_map.get(f.id, 0),
                "created_at": f.created_at.isoformat(),
            }
            for f in farmers
        ]
        return cols, rows, total

    if report_type == "crops":
        conds = []
        if status_filter and status_filter != "all":
            conds.append(CropListing.status == status_filter)
        if start_dt:
            conds.append(CropListing.created_at >= start_dt)
        if end_dt:
            conds.append(CropListing.created_at <= end_dt)
        total = int(db.scalar(select(func.count(CropListing.id)).where(*conds)) or 0)
        crops_db = db.scalars(
            select(CropListing)
            .options(joinedload(CropListing.farmer))
            .where(*conds)
            .order_by(CropListing.created_at.desc())
            .offset(offset)
            .limit(page_size)
        ).all()
        cols = ["crop_id", "crop_name", "category", "farmer_name", "quantity", "unit", "min_price_inr", "status", "moderation_status", "created_at"]
        rows = [
            {
                "crop_id": str(c.id),
                "crop_name": c.crop_name,
                "category": c.category,
                "farmer_name": c.farmer.full_name if c.farmer else "",
                "quantity": str(c.quantity),
                "unit": c.unit,
                "min_price_inr": str(c.min_price_per_unit),
                "status": c.status,
                "moderation_status": c.moderation_status,
                "created_at": c.created_at.isoformat(),
            }
            for c in crops_db
        ]
        return cols, rows, total

    if report_type == "orders":
        conds = []
        if status_filter and status_filter != "all":
            conds.append(Order.status == status_filter)
        if start_dt:
            conds.append(Order.created_at >= start_dt)
        if end_dt:
            conds.append(Order.created_at <= end_dt)
        total = int(db.scalar(select(func.count(Order.id)).where(*conds)) or 0)
        orders_db = db.scalars(
            select(Order)
            .options(joinedload(Order.buyer), joinedload(Order.farmer))
            .where(*conds)
            .order_by(Order.created_at.desc())
            .offset(offset)
            .limit(page_size)
        ).all()
        cols = ["order_number", "crop_name", "buyer_name", "farmer_name", "quantity", "unit", "total_amount_inr", "status", "payment_status", "created_at"]
        rows = [
            {
                "order_number": o.order_number,
                "crop_name": o.crop_name,
                "buyer_name": o.buyer.full_name if o.buyer else "",
                "farmer_name": o.farmer.full_name if o.farmer else "",
                "quantity": str(o.quantity),
                "unit": o.unit,
                "total_amount_inr": str(o.total_amount),
                "status": o.status,
                "payment_status": o.payment_status,
                "created_at": o.created_at.isoformat(),
            }
            for o in orders_db
        ]
        return cols, rows, total

    if report_type == "bids":
        conds = []
        if status_filter and status_filter != "all":
            conds.append(Bid.status == status_filter)
        if start_dt:
            conds.append(Bid.created_at >= start_dt)
        if end_dt:
            conds.append(Bid.created_at <= end_dt)
        total = int(db.scalar(select(func.count(Bid.id)).where(*conds)) or 0)
        bids_db = db.scalars(
            select(Bid)
            .options(joinedload(Bid.buyer), joinedload(Bid.listing))
            .where(*conds)
            .order_by(Bid.created_at.desc())
            .offset(offset)
            .limit(page_size)
        ).all()
        cols = ["bid_id", "crop_name", "buyer_name", "quantity_requested", "offered_price_inr", "total_amount_inr", "status", "created_at"]
        rows = [
            {
                "bid_id": str(b.id),
                "crop_name": b.listing.crop_name if b.listing else "Group Pool",
                "buyer_name": b.buyer.full_name if b.buyer else "",
                "quantity_requested": str(b.quantity_requested),
                "offered_price_inr": str(b.offered_price_per_unit),
                "total_amount_inr": str(b.total_amount),
                "status": b.status,
                "created_at": b.created_at.isoformat(),
            }
            for b in bids_db
        ]
        return cols, rows, total

    if report_type == "payments":
        conds = []
        if status_filter and status_filter != "all":
            conds.append(Payment.status == status_filter)
        if start_dt:
            conds.append(Payment.created_at >= start_dt)
        if end_dt:
            conds.append(Payment.created_at <= end_dt)
        total = int(db.scalar(select(func.count(Payment.id)).where(*conds)) or 0)
        pays_db = db.scalars(
            select(Payment)
            .options(joinedload(Payment.order), joinedload(Payment.buyer))
            .where(*conds)
            .order_by(Payment.created_at.desc())
            .offset(offset)
            .limit(page_size)
        ).all()
        cols = ["payment_reference", "order_number", "buyer_name", "provider", "amount_inr", "currency", "status", "needs_reconciliation", "created_at"]
        rows = [
            {
                "payment_reference": p.payment_reference,
                "order_number": p.order.order_number if p.order else "",
                "buyer_name": p.buyer.full_name if p.buyer else "",
                "provider": p.provider,
                "amount_inr": str(p.amount),
                "currency": p.currency,
                "status": p.status,
                "needs_reconciliation": p.needs_reconciliation,
                "created_at": p.created_at.isoformat(),
            }
            for p in pays_db
        ]
        return cols, rows, total

    if report_type == "refunds":
        conds = []
        if status_filter and status_filter != "all":
            conds.append(PaymentRefund.status == status_filter)
        if start_dt:
            conds.append(PaymentRefund.created_at >= start_dt)
        if end_dt:
            conds.append(PaymentRefund.created_at <= end_dt)
        total = int(db.scalar(select(func.count(PaymentRefund.id)).where(*conds)) or 0)
        refunds_db = db.scalars(
            select(PaymentRefund)
            .options(joinedload(PaymentRefund.order), joinedload(PaymentRefund.payment))
            .where(*conds)
            .order_by(PaymentRefund.created_at.desc())
            .offset(offset)
            .limit(page_size)
        ).all()
        cols = ["refund_reference", "payment_reference", "order_number", "amount_inr", "status", "reason", "created_at"]
        rows = [
            {
                "refund_reference": r.refund_reference,
                "payment_reference": r.payment.payment_reference if r.payment else "",
                "order_number": r.order.order_number if r.order else "",
                "amount_inr": str(r.amount),
                "status": r.status,
                "reason": r.reason or "",
                "created_at": r.created_at.isoformat(),
            }
            for r in refunds_db
        ]
        return cols, rows, total

    if report_type == "deliveries":
        conds = []
        if status_filter and status_filter != "all":
            conds.append(Delivery.status == status_filter)
        if start_dt:
            conds.append(Delivery.created_at >= start_dt)
        if end_dt:
            conds.append(Delivery.created_at <= end_dt)
        total = int(db.scalar(select(func.count(Delivery.id)).where(*conds)) or 0)
        dels_db = db.scalars(
            select(Delivery)
            .options(joinedload(Delivery.order), joinedload(Delivery.transporter))
            .where(*conds)
            .order_by(Delivery.created_at.desc())
            .offset(offset)
            .limit(page_size)
        ).all()
        cols = ["delivery_reference", "order_number", "delivery_method", "status", "transporter_name", "scheduled_pickup_at", "delivered_at", "completed_at"]
        rows = [
            {
                "delivery_reference": d.delivery_reference,
                "order_number": d.order.order_number if d.order else "",
                "delivery_method": d.delivery_method,
                "status": d.status,
                "transporter_name": d.transporter.full_name if d.transporter else "Buyer Pickup",
                "scheduled_pickup_at": d.scheduled_pickup_at.isoformat() if d.scheduled_pickup_at else "",
                "delivered_at": d.delivered_at.isoformat() if d.delivered_at else "",
                "completed_at": d.completed_at.isoformat() if d.completed_at else "",
            }
            for d in dels_db
        ]
        return cols, rows, total

    # transporters
    conds = []
    if status_filter and status_filter != "all":
        conds.append(TransporterProfile.account_status == status_filter)
    if start_dt:
        conds.append(TransporterProfile.created_at >= start_dt)
    if end_dt:
        conds.append(TransporterProfile.created_at <= end_dt)
    total = int(db.scalar(select(func.count(TransporterProfile.user_id)).where(*conds)) or 0)
    tps = db.scalars(
        select(TransporterProfile)
        .where(*conds)
        .order_by(TransporterProfile.created_at.desc())
        .offset(offset)
        .limit(page_size)
    ).all()
    tp_ids = [t.user_id for t in tps]
    del_counts: dict[UUID, tuple[int, int]] = {}
    if tp_ids:
        for tid, tot_d, comp_d in db.execute(
            select(
                Delivery.transporter_id,
                func.count(Delivery.id),
                func.coalesce(func.sum(case((Delivery.status == "completed", 1), else_=0)), 0),
            )
            .where(Delivery.transporter_id.in_(tp_ids))
            .group_by(Delivery.transporter_id)
        ).all():
            if tid:
                del_counts[tid] = (int(tot_d or 0), int(comp_d or 0))
    cols = ["transporter_id", "display_name", "transport_business_name", "vehicle_type", "vehicle_registration_ref", "account_status", "availability_status", "assigned_deliveries", "completed_deliveries"]
    rows = [
        {
            "transporter_id": str(t.user_id),
            "display_name": t.display_name,
            "transport_business_name": t.transport_business_name,
            "vehicle_type": t.vehicle_type,
            "vehicle_registration_ref": t.vehicle_registration_ref,
            "account_status": t.account_status,
            "availability_status": t.availability_status,
            "assigned_deliveries": del_counts.get(t.user_id, (0, 0))[0],
            "completed_deliveries": del_counts.get(t.user_id, (0, 0))[1],
        }
        for t in tps
    ]
    return cols, rows, total


def get_report(
    db: Session,
    *,
    report_type: AdminReportType,
    from_date: date | None = None,
    to_date: date | None = None,
    role: str | None = None,
    status_filter: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> AdminReportResponse:
    cols, rows, total = _query_report_rows(
        db,
        report_type=report_type,
        from_date=from_date,
        to_date=to_date,
        role=role,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    return AdminReportResponse(
        report_type=report_type,
        columns=cols,
        rows=rows,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        generated_at=utc_now(),
    )


def export_report_csv(
    db: Session,
    *,
    admin: User,
    report_type: AdminReportType,
    from_date: date | None = None,
    to_date: date | None = None,
    role: str | None = None,
    status_filter: str | None = None,
) -> str:
    cols, rows, total = _query_report_rows(
        db,
        report_type=report_type,
        from_date=from_date,
        to_date=to_date,
        role=role,
        status_filter=status_filter,
        page=1,
        page_size=1000,
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer, quoting=csv.QUOTE_ALL, lineterminator="\n")
    writer.writerow(cols)
    for r in rows:
        writer.writerow([_csv_safe_cell(r.get(col)) for col in cols])

    audit_service.record_admin_audit(
        db,
        admin_id=admin.id,
        action="export_report",
        target_type="report",
        target_id=admin.id,
        details={
            "report_type": report_type,
            "exported_rows": len(rows),
            "total_matching": total,
            "from_date": from_date.isoformat() if from_date else None,
            "to_date": to_date.isoformat() if to_date else None,
            "status_filter": status_filter,
        },
    )
    db.commit()
    return buffer.getvalue()
