import math
from decimal import Decimal
from uuid import UUID

from fastapi import status
from sqlalchemy import Numeric, case, cast, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppException
from app.db.base import utc_now
from app.models.bid import Bid
from app.models.crop import CropListing
from app.models.order import Order
from app.models.pool import GroupPoolMember
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.crop import (
    CropCreateRequest,
    CropListingResponse,
    CropStatus,
    CropUpdateRequest,
    FarmerDashboardCategoryStat,
    FarmerDashboardSummaryResponse,
    FarmerEditableStatus,
)

LOCKED_CROP_STATUSES = {"in_pool", "reserved", "sold", "archived"}

ALLOWED_STATUS_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"active", "archived"},
    "active": {"draft", "archived"},
    "expired": {"active", "archived"},
    "archived": {"draft"},
}


def _get_crop_or_404(db: Session, crop_id: UUID) -> CropListing:
    crop = db.get(CropListing, crop_id)
    if crop is None:
        raise AppException(
            detail="Crop listing not found.",
            code="CROP_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return crop


def lock_crop_for_transaction(db: Session, crop_id: UUID) -> CropListing:
    """
    Acquire a row-level PostgreSQL FOR UPDATE lock on a single crop listing.

    Concurrency protocol for Phase 4.1 and Phase 5+ (bids, orders, pool joins):
    - Callers MUST acquire this parent crop_listings row lock BEFORE checking
      crop.status/quantity or reading/inserting child rows (bids, orders,
      group_pool_members).
    - Because both farmer lifecycle mutations (update/status/archive/delete) and
      buyer/pool transactions lock the parent crop row first in canonical order,
      concurrent operations serialize cleanly on that single row under PostgreSQL
      READ COMMITTED without global/table locks or lock-order deadlocks.
    - SQLite compiles `.with_for_update()` as a no-op for unit tests.
    """
    crop = db.scalar(
        select(CropListing)
        .where(CropListing.id == crop_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if crop is None:
        raise AppException(
            detail="Crop listing not found.",
            code="CROP_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return crop


def _get_owned_crop_for_update(
    db: Session, crop_id: UUID, farmer: User
) -> CropListing:
    crop = lock_crop_for_transaction(db, crop_id)
    if crop.farmer_id != farmer.id:
        raise AppException(
            detail="You do not have permission to modify another farmer's crop listing.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return crop


def _has_active_relations(db: Session, crop_id: UUID) -> bool:
    active_bid = db.scalar(
        select(Bid.id).where(
            Bid.listing_id == crop_id,
            Bid.status.in_(["pending", "countered", "accepted"]),
        )
    )
    if active_bid is not None:
        return True

    active_order = db.scalar(
        select(Order.id).where(
            Order.listing_id == crop_id,
            Order.status.notin_(["completed", "cancelled"]),
        )
    )
    if active_order is not None:
        return True

    active_pool_member = db.scalar(
        select(GroupPoolMember.id).where(
            GroupPoolMember.crop_listing_id == crop_id,
            GroupPoolMember.status.in_(["joined", "confirmed"]),
        )
    )
    return active_pool_member is not None


def _has_pending_accepted_bid(db: Session, crop: CropListing) -> bool:
    """Return True when a convertible accepted bid on this listing awaits order conversion."""
    converted_order_exists = select(Order.id).where(Order.bid_id == Bid.id).exists()
    pending_accepted = db.scalar(
        select(Bid.id).where(
            Bid.listing_id == crop.id,
            Bid.status == "accepted",
            Bid.quantity_requested <= crop.quantity,
            ~converted_order_exists,
        )
    )
    return pending_accepted is not None


def _has_any_relations(db: Session, crop_id: UUID) -> bool:
    any_bid = db.scalar(select(Bid.id).where(Bid.listing_id == crop_id))
    if any_bid is not None:
        return True
    any_order = db.scalar(select(Order.id).where(Order.listing_id == crop_id))
    if any_order is not None:
        return True
    any_pool = db.scalar(
        select(GroupPoolMember.id).where(GroupPoolMember.crop_listing_id == crop_id)
    )
    return any_pool is not None


def list_my_crops(
    db: Session,
    farmer: User,
    q: str | None = None,
    category: str | None = None,
    status_filter: CropStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[CropListingResponse]:
    """List paginated crop listings owned by the authenticated farmer."""
    conditions = [CropListing.farmer_id == farmer.id]

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        conditions.append(
            or_(
                CropListing.crop_name.ilike(pattern),
                CropListing.variety.ilike(pattern),
                CropListing.district.ilike(pattern),
                CropListing.state.ilike(pattern),
            )
        )
    if category and category.strip() and category != "all":
        conditions.append(CropListing.category == category.strip())
    if status_filter:
        conditions.append(CropListing.status == status_filter)

    total = int(
        db.scalar(select(func.count(CropListing.id)).where(*conditions)) or 0
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    rows = db.scalars(
        select(CropListing)
        .where(*conditions)
        .order_by(CropListing.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse[CropListingResponse](
        items=[CropListingResponse.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def create_crop_listing(
    db: Session, farmer: User, payload: CropCreateRequest
) -> CropListingResponse:
    """Create a new crop listing owned by the authenticated farmer."""
    crop = CropListing(
        farmer_id=farmer.id,
        crop_name=payload.crop_name.strip(),
        category=payload.category.strip(),
        variety=payload.variety.strip() if payload.variety else None,
        quantity=payload.quantity,
        initial_quantity=payload.quantity,
        unit=payload.unit,
        min_price_per_unit=payload.min_price_per_unit,
        quality_grade=payload.quality_grade,
        harvest_date=payload.harvest_date,
        available_until=payload.available_until,
        description=payload.description.strip() if payload.description else None,
        state=payload.state.strip(),
        district=payload.district.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
        image_urls=payload.image_urls,
        status=payload.status,
        is_demo=False,
    )
    db.add(crop)
    db.commit()
    db.refresh(crop)
    return CropListingResponse.model_validate(crop)


def get_crop_listing(
    db: Session, crop_id: UUID, current_user: User
) -> CropListingResponse:
    """Retrieve a single crop listing with visibility and moderation checks for non-owners."""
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
    if crop.farmer_id != current_user.id and current_user.role != "admin":
        if (
            crop.status in ("draft", "archived")
            or crop.moderation_status != "clear"
            or crop.farmer is None
            or not crop.farmer.is_active
        ):
            raise AppException(
                detail="You do not have permission to view this private crop listing.",
                code="FORBIDDEN",
                status_code=status.HTTP_403_FORBIDDEN,
            )
    return CropListingResponse.model_validate(crop)


def update_crop_listing(
    db: Session, crop_id: UUID, farmer: User, payload: CropUpdateRequest
) -> CropListingResponse:
    """Update editable fields of a farmer's crop listing under row-level lock."""
    crop = _get_owned_crop_for_update(db, crop_id, farmer)
    if crop.status in LOCKED_CROP_STATUSES:
        raise AppException(
            detail=f"Cannot edit crop listing while status is '{crop.status}'.",
            code="CROP_LOCKED",
            status_code=status.HTTP_409_CONFLICT,
        )

    normalized_crop_name = payload.crop_name.strip()
    normalized_category = payload.category.strip()
    normalized_variety = payload.variety.strip() if payload.variety else None
    normalized_quantity = Decimal(payload.quantity).quantize(Decimal("0.001"))
    current_quantity = Decimal(crop.quantity).quantize(Decimal("0.001"))

    if _has_pending_accepted_bid(db, crop):
        critical_field_changed = (
            normalized_crop_name != crop.crop_name
            or normalized_category != crop.category
            or normalized_variety != crop.variety
            or normalized_quantity != current_quantity
            or payload.unit != crop.unit
            or payload.quality_grade != crop.quality_grade
        )
        if critical_field_changed:
            raise AppException(
                detail=(
                    "Cannot modify crop identity, quantity, unit, or quality grade "
                    "while an accepted bid is awaiting order conversion."
                ),
                code="CROP_FIELDS_LOCKED_BY_ACCEPTED_BID",
                status_code=status.HTTP_409_CONFLICT,
            )

    crop.crop_name = normalized_crop_name
    crop.category = normalized_category
    crop.variety = normalized_variety
    crop.quantity = payload.quantity
    if not _has_any_relations(db, crop.id):
        crop.initial_quantity = payload.quantity
    elif payload.quantity > crop.initial_quantity:
        crop.initial_quantity = payload.quantity
    crop.unit = payload.unit
    crop.min_price_per_unit = payload.min_price_per_unit
    crop.quality_grade = payload.quality_grade
    crop.harvest_date = payload.harvest_date
    crop.available_until = payload.available_until
    crop.description = payload.description.strip() if payload.description else None
    crop.state = payload.state.strip()
    crop.district = payload.district.strip()
    crop.latitude = payload.latitude
    crop.longitude = payload.longitude
    crop.image_urls = payload.image_urls

    db.add(crop)
    db.commit()
    db.refresh(crop)
    return CropListingResponse.model_validate(crop)


def update_crop_status(
    db: Session, crop_id: UUID, farmer: User, new_status: FarmerEditableStatus
) -> CropListingResponse:
    """
    Transition a farmer's crop listing between allowed lifecycle states under row lock.

    Enforces:
    - Manual archive -> draft -> active restoration only when zero transactional
      history exists and remaining quantity is positive.
    - Historical soft-archives and admin-moderated archives cannot be restored.
    - Active relations (bids/orders/pool commitments) block unpublishing/archival.
    """
    crop = _get_owned_crop_for_update(db, crop_id, farmer)
    if crop.status == new_status:
        return CropListingResponse.model_validate(crop)

    allowed = ALLOWED_STATUS_TRANSITIONS.get(crop.status, set())
    if new_status not in allowed:
        raise AppException(
            detail=f"Cannot transition crop listing from '{crop.status}' to '{new_status}'.",
            code="INVALID_STATUS_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )

    if crop.status == "archived" and new_status == "draft":
        if crop.archive_reason == "admin_moderation":
            raise AppException(
                detail="Listings archived by admin moderation cannot be restored by the farmer.",
                code="MODERATION_ARCHIVED_LOCKED",
                status_code=status.HTTP_409_CONFLICT,
            )
        if crop.archive_reason == "historical_records" or _has_any_relations(db, crop.id):
            raise AppException(
                detail="Listings archived with historical bids, orders, or group-pool records cannot be restored.",
                code="HISTORICAL_LISTING_LOCKED",
                status_code=status.HTTP_409_CONFLICT,
            )
        if crop.quantity <= Decimal("0"):
            raise AppException(
                detail="Depleted crop listings with zero remaining quantity cannot be restored.",
                code="CROP_QUANTITY_DEPLETED",
                status_code=status.HTTP_409_CONFLICT,
            )
        crop.archive_reason = None
        crop.archived_at = None

    if new_status in ("draft", "archived") and _has_active_relations(db, crop.id):
        raise AppException(
            detail="Cannot unpublish or archive a listing with active bids, orders, or pool commitments.",
            code="ACTIVE_RELATIONS_EXIST",
            status_code=status.HTTP_409_CONFLICT,
        )

    if new_status == "active" and crop.quantity <= Decimal("0"):
        raise AppException(
            detail="Cannot publish a crop listing with zero remaining quantity.",
            code="CROP_QUANTITY_DEPLETED",
            status_code=status.HTTP_409_CONFLICT,
        )

    if new_status == "archived":
        crop.archive_reason = (
            "historical_records" if _has_any_relations(db, crop.id) else "manual"
        )
        crop.archived_at = utc_now()

    crop.status = new_status
    db.add(crop)
    db.commit()
    db.refresh(crop)
    return CropListingResponse.model_validate(crop)


def delete_crop_listing(db: Session, crop_id: UUID, farmer: User) -> dict[str, str]:
    """
    Delete an unreferenced crop listing or soft-archive it if historical references exist.

    Acquires a FOR UPDATE row lock first so concurrent bid, order, or pool creation
    cannot commit against a listing mid-deletion.
    """
    crop = _get_owned_crop_for_update(db, crop_id, farmer)

    if _has_active_relations(db, crop.id):
        raise AppException(
            detail="Cannot delete a listing tied to active bids, orders, or group pools.",
            code="CROP_HAS_ACTIVE_REFERENCES",
            status_code=status.HTTP_409_CONFLICT,
        )

    if _has_any_relations(db, crop.id):
        crop.status = "archived"
        crop.archive_reason = "historical_records"
        crop.archived_at = utc_now()
        db.add(crop)
        db.commit()
        return {"message": "Listing had historical records and was archived."}

    db.delete(crop)
    db.commit()
    return {"message": "Crop listing deleted successfully."}


def get_farmer_dashboard_summary(
    db: Session, farmer: User
) -> FarmerDashboardSummaryResponse:
    """
    Compute real-time farmer dashboard KPIs and active category breakdown in PostgreSQL.

    Category breakdown semantics:
    - Aggregates ONLY listings with status = 'active' so draft, expired,
      archived, reserved, in_pool, and sold lots never pollute the active
      inventory valuation chart.
    """
    zero_currency = cast(Decimal("0.00"), Numeric(14, 2))
    zero_qty = cast(Decimal("0.000"), Numeric(14, 3))

    listing_agg = db.execute(
        select(
            func.count(CropListing.id).label("total_listings"),
            func.coalesce(
                func.sum(case((CropListing.status == "active", 1), else_=0)), 0
            ).label("active_listings"),
            func.coalesce(
                func.sum(case((CropListing.status == "draft", 1), else_=0)), 0
            ).label("draft_listings"),
            func.coalesce(
                func.sum(
                    case(
                        (CropListing.status.in_(["archived", "sold"]), 1),
                        else_=0,
                    )
                ),
                0,
            ).label("archived_or_sold_listings"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            CropListing.status == "active",
                            CropListing.quantity * CropListing.min_price_per_unit,
                        ),
                        else_=zero_currency,
                    )
                ),
                zero_currency,
            ).label("estimated_active_value"),
        ).where(CropListing.farmer_id == farmer.id)
    ).one()

    category_rows = db.execute(
        select(
            CropListing.category,
            func.count(CropListing.id).label("listing_count"),
            func.coalesce(func.sum(CropListing.quantity), zero_qty).label(
                "total_quantity"
            ),
            func.coalesce(
                func.sum(CropListing.quantity * CropListing.min_price_per_unit),
                zero_currency,
            ).label("estimated_value"),
        )
        .where(
            CropListing.farmer_id == farmer.id,
            CropListing.status == "active",
        )
        .group_by(CropListing.category)
        .order_by(CropListing.category.asc())
    ).all()

    category_breakdown = [
        FarmerDashboardCategoryStat(
            category=row.category,
            listing_count=int(row.listing_count),
            total_quantity=Decimal(str(row.total_quantity or 0)).quantize(
                Decimal("0.001")
            ),
            estimated_value=Decimal(str(row.estimated_value or 0)).quantize(
                Decimal("0.01")
            ),
        )
        for row in category_rows
    ]

    incoming_open_bids = int(
        db.scalar(
            select(func.count(Bid.id))
            .join(CropListing, Bid.listing_id == CropListing.id)
            .where(
                CropListing.farmer_id == farmer.id,
                Bid.status.in_(["pending", "countered"]),
            )
        )
        or 0
    )

    active_pool_memberships = int(
        db.scalar(
            select(func.count(GroupPoolMember.id)).where(
                GroupPoolMember.farmer_id == farmer.id,
                GroupPoolMember.status.in_(["joined", "confirmed"]),
            )
        )
        or 0
    )

    order_agg = db.execute(
        select(
            func.coalesce(
                func.sum(
                    case(
                        (Order.status.notin_(["completed", "cancelled"]), 1),
                        else_=0,
                    )
                ),
                0,
            ).label("active_orders_count"),
            func.coalesce(
                func.sum(
                    case(
                        (Order.status == "completed", Order.total_amount),
                        else_=zero_currency,
                    )
                ),
                zero_currency,
            ).label("completed_orders_value"),
        ).where(Order.farmer_id == farmer.id)
    ).one()

    recent_listings = db.scalars(
        select(CropListing)
        .where(CropListing.farmer_id == farmer.id)
        .order_by(CropListing.created_at.desc())
        .limit(5)
    ).all()

    return FarmerDashboardSummaryResponse(
        total_listings=int(listing_agg.total_listings or 0),
        active_listings=int(listing_agg.active_listings or 0),
        draft_listings=int(listing_agg.draft_listings or 0),
        archived_or_sold_listings=int(listing_agg.archived_or_sold_listings or 0),
        estimated_active_value=Decimal(
            str(listing_agg.estimated_active_value or 0)
        ).quantize(Decimal("0.01")),
        incoming_open_bids=incoming_open_bids,
        active_pool_memberships=active_pool_memberships,
        active_orders_count=int(order_agg.active_orders_count or 0),
        completed_orders_value=Decimal(
            str(order_agg.completed_orders_value or 0)
        ).quantize(Decimal("0.01")),
        category_breakdown=category_breakdown,
        recent_listings=[CropListingResponse.model_validate(c) for c in recent_listings],
    )
