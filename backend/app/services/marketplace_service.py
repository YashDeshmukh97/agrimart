import math
from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import status
from sqlalchemy import Numeric, case, cast, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppException
from app.models.crop import CropListing
from app.models.mandi import Mandi, MandiPrice
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.marketplace import (
    BuyerDashboardSummaryResponse,
    MandiBenchmarkSummary,
    MarketplaceCategorySummary,
    MarketplaceCropCardResponse,
    MarketplaceCropDetailResponse,
    MarketplaceSortBy,
    PublicFarmerSummary,
)


def _eligible_conditions(farmer_model: type[User] = User) -> list:
    """Return canonical SQL predicates for marketplace-visible produce listings."""
    return [
        CropListing.status == "active",
        CropListing.moderation_status == "clear",
        CropListing.quantity > Decimal("0"),
        farmer_model.is_active.is_(True),
    ]


def _build_public_farmer_summary(farmer: User) -> PublicFarmerSummary:
    """Project only public, non-PII farmer attributes for marketplace responses."""
    fp = farmer.farmer_profile
    return PublicFarmerSummary(
        display_name=farmer.full_name,
        farm_name=fp.fpo_name if fp is not None else None,
        village_or_city=farmer.village_or_city,
        district=farmer.district,
        state=farmer.state,
        verification_status=farmer.verification_status,  # type: ignore[arg-type]
        farm_size_acres=fp.farm_size_acres if fp is not None else None,
        primary_crops=list(fp.primary_crops) if fp is not None and fp.primary_crops else [],
    )


def _to_card_response(crop: CropListing) -> MarketplaceCropCardResponse:
    return MarketplaceCropCardResponse(
        id=crop.id,
        crop_name=crop.crop_name,
        category=crop.category,
        variety=crop.variety,
        quantity=crop.quantity,
        initial_quantity=crop.initial_quantity,
        unit=crop.unit,  # type: ignore[arg-type]
        min_price_per_unit=crop.min_price_per_unit,
        quality_grade=crop.quality_grade,  # type: ignore[arg-type]
        harvest_date=crop.harvest_date,
        available_until=crop.available_until,
        description=crop.description,
        state=crop.state,
        district=crop.district,
        latitude=crop.latitude,
        longitude=crop.longitude,
        image_urls=list(crop.image_urls or []),
        status=crop.status,  # type: ignore[arg-type]
        is_demo=crop.is_demo,
        created_at=crop.created_at,
        farmer=_build_public_farmer_summary(crop.farmer),
    )


def _validate_filter_ranges(
    min_price: Decimal | None,
    max_price: Decimal | None,
    min_quantity: Decimal | None,
    max_quantity: Decimal | None,
    harvest_from: date | None,
    harvest_to: date | None,
) -> None:
    if min_price is not None and max_price is not None and min_price > max_price:
        raise AppException(
            detail="Minimum price cannot be greater than maximum price.",
            code="INVALID_FILTER_RANGE",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    if min_quantity is not None and max_quantity is not None and min_quantity > max_quantity:
        raise AppException(
            detail="Minimum quantity cannot be greater than maximum quantity.",
            code="INVALID_FILTER_RANGE",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    if harvest_from is not None and harvest_to is not None and harvest_from > harvest_to:
        raise AppException(
            detail="Harvest start date cannot be later than harvest end date.",
            code="INVALID_FILTER_RANGE",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )


def list_marketplace_crops(
    db: Session,
    search: str | None = None,
    category: str | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    min_quantity: Decimal | None = None,
    max_quantity: Decimal | None = None,
    location: str | None = None,
    harvest_from: date | None = None,
    harvest_to: date | None = None,
    sort_by: MarketplaceSortBy = "newest",
    page: int = 1,
    page_size: int = 12,
) -> PaginatedResponse[MarketplaceCropCardResponse]:
    """Query marketplace-eligible crop listings with DB filtering, sorting, and pagination."""
    _validate_filter_ranges(
        min_price=min_price,
        max_price=max_price,
        min_quantity=min_quantity,
        max_quantity=max_quantity,
        harvest_from=harvest_from,
        harvest_to=harvest_to,
    )

    conditions = _eligible_conditions()

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                CropListing.crop_name.ilike(pattern),
                CropListing.category.ilike(pattern),
                CropListing.variety.ilike(pattern),
                CropListing.district.ilike(pattern),
                CropListing.state.ilike(pattern),
                User.full_name.ilike(pattern),
                User.district.ilike(pattern),
                User.state.ilike(pattern),
                User.village_or_city.ilike(pattern),
            )
        )

    if category and category.strip() and category.strip().lower() != "all":
        conditions.append(func.lower(CropListing.category) == category.strip().lower())

    if min_price is not None:
        conditions.append(CropListing.min_price_per_unit >= min_price)
    if max_price is not None:
        conditions.append(CropListing.min_price_per_unit <= max_price)

    if min_quantity is not None:
        conditions.append(CropListing.quantity >= min_quantity)
    if max_quantity is not None:
        conditions.append(CropListing.quantity <= max_quantity)

    if location and location.strip():
        loc_pattern = f"%{location.strip()}%"
        conditions.append(
            or_(
                CropListing.district.ilike(loc_pattern),
                CropListing.state.ilike(loc_pattern),
                User.district.ilike(loc_pattern),
                User.state.ilike(loc_pattern),
                User.village_or_city.ilike(loc_pattern),
            )
        )

    if harvest_from is not None:
        conditions.append(CropListing.harvest_date >= harvest_from)
    if harvest_to is not None:
        conditions.append(CropListing.harvest_date <= harvest_to)

    sort_clauses = {
        "newest": (CropListing.created_at.desc(), CropListing.id.desc()),
        "oldest": (CropListing.created_at.asc(), CropListing.id.asc()),
        "price_asc": (
            CropListing.min_price_per_unit.asc(),
            CropListing.created_at.desc(),
            CropListing.id.desc(),
        ),
        "price_desc": (
            CropListing.min_price_per_unit.desc(),
            CropListing.created_at.desc(),
            CropListing.id.desc(),
        ),
        "quantity_desc": (
            CropListing.quantity.desc(),
            CropListing.created_at.desc(),
            CropListing.id.desc(),
        ),
        "quantity_asc": (
            CropListing.quantity.asc(),
            CropListing.created_at.desc(),
            CropListing.id.desc(),
        ),
    }[sort_by]

    total = int(
        db.scalar(
            select(func.count(CropListing.id))
            .select_from(CropListing)
            .join(User, CropListing.farmer_id == User.id)
            .where(*conditions)
        )
        or 0
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    rows = db.scalars(
        select(CropListing)
        .join(User, CropListing.farmer_id == User.id)
        .options(joinedload(CropListing.farmer).joinedload(User.farmer_profile))
        .where(*conditions)
        .order_by(*sort_clauses)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse[MarketplaceCropCardResponse](
        items=[_to_card_response(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def _find_mandi_benchmark(db: Session, crop: CropListing) -> MandiBenchmarkSummary | None:
    """Retrieve the closest latest verified (or fallback demo) mandi price record."""
    from app.services.mandi_service import compute_freshness

    match = db.execute(
        select(MandiPrice, Mandi)
        .join(Mandi, MandiPrice.mandi_id == Mandi.id)
        .where(
            func.lower(MandiPrice.crop_name) == crop.crop_name.strip().lower(),
            Mandi.is_active.is_(True),
        )
        .order_by(
            MandiPrice.is_demo.asc(),
            case(
                (func.lower(Mandi.district) == crop.district.strip().lower(), 0),
                else_=1,
            ),
            case(
                (func.lower(Mandi.state) == crop.state.strip().lower(), 0),
                else_=1,
            ),
            MandiPrice.recorded_date.desc(),
            MandiPrice.created_at.desc(),
        )
        .limit(1)
    ).first()

    if match is None:
        return None
    price_row, mandi_row = match
    age_days, freshness_status = compute_freshness(
        price_row.recorded_date, is_demo=bool(price_row.is_demo)
    )
    return MandiBenchmarkSummary(
        mandi_name=mandi_row.name,
        district=mandi_row.district,
        state=mandi_row.state,
        min_price=price_row.min_price,
        modal_price=price_row.modal_price,
        max_price=price_row.max_price,
        unit=price_row.unit,
        recorded_date=price_row.recorded_date,
        source=price_row.source,
        source_reference=price_row.source_reference,
        fetched_at=price_row.fetched_at,
        is_demo=price_row.is_demo,
        age_days=age_days,
        freshness_status=freshness_status,
    )


def get_marketplace_crop_detail(
    db: Session, crop_id: UUID
) -> MarketplaceCropDetailResponse:
    """Retrieve a single marketplace-eligible listing or enforce availability guards."""
    crop = db.scalar(
        select(CropListing)
        .options(joinedload(CropListing.farmer).joinedload(User.farmer_profile))
        .where(CropListing.id == crop_id)
    )
    if crop is None:
        raise AppException(
            detail="Crop listing not found.",
            code="CROP_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if (
        crop.status in ("draft", "archived")
        or crop.moderation_status != "clear"
        or not crop.farmer.is_active
    ):
        raise AppException(
            detail="This crop listing is private or unavailable for marketplace viewing.",
            code="LISTING_PRIVATE",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if crop.status != "active" or crop.quantity <= Decimal("0"):
        raise AppException(
            detail=f"Listing is currently '{crop.status}' and unavailable on the marketplace.",
            code="LISTING_UNAVAILABLE",
            status_code=status.HTTP_409_CONFLICT,
        )

    card = _to_card_response(crop)
    benchmark = _find_mandi_benchmark(db, crop)
    return MarketplaceCropDetailResponse(
        **card.model_dump(),
        updated_at=crop.updated_at,
        mandi_benchmark=benchmark,
    )


def get_marketplace_categories(db: Session) -> list[MarketplaceCategorySummary]:
    """Compute active marketplace category counts, quantities, and price ranges in SQL."""
    zero_qty = cast(Decimal("0.000"), Numeric(14, 3))
    zero_price = cast(Decimal("0.00"), Numeric(12, 2))

    rows = db.execute(
        select(
            CropListing.category,
            func.count(CropListing.id).label("listing_count"),
            func.coalesce(func.sum(CropListing.quantity), zero_qty).label("total_quantity"),
            func.coalesce(func.min(CropListing.min_price_per_unit), zero_price).label(
                "min_price_per_unit"
            ),
            func.coalesce(func.max(CropListing.min_price_per_unit), zero_price).label(
                "max_price_per_unit"
            ),
        )
        .select_from(CropListing)
        .join(User, CropListing.farmer_id == User.id)
        .where(*_eligible_conditions())
        .group_by(CropListing.category)
        .order_by(func.count(CropListing.id).desc(), CropListing.category.asc())
    ).all()

    return [
        MarketplaceCategorySummary(
            category=row.category,
            listing_count=int(row.listing_count),
            total_quantity=Decimal(str(row.total_quantity or 0)).quantize(Decimal("0.001")),
            min_price_per_unit=Decimal(str(row.min_price_per_unit or 0)).quantize(
                Decimal("0.01")
            ),
            max_price_per_unit=Decimal(str(row.max_price_per_unit or 0)).quantize(
                Decimal("0.01")
            ),
        )
        for row in rows
    ]


def get_buyer_recent_crops(
    db: Session, limit: int = 6
) -> list[MarketplaceCropCardResponse]:
    """Return latest marketplace-eligible crop listings ordered deterministically."""
    rows = db.scalars(
        select(CropListing)
        .join(User, CropListing.farmer_id == User.id)
        .options(joinedload(CropListing.farmer).joinedload(User.farmer_profile))
        .where(*_eligible_conditions())
        .order_by(CropListing.created_at.desc(), CropListing.id.desc())
        .limit(limit)
    ).all()

    return [_to_card_response(row) for row in rows]


def get_buyer_dashboard_summary(
    db: Session, buyer: User
) -> BuyerDashboardSummaryResponse:
    """Compute personalized buyer welcome data and PostgreSQL marketplace KPIs."""
    db.refresh(buyer)
    zero_qty = cast(Decimal("0.000"), Numeric(14, 3))

    agg = db.execute(
        select(
            func.count(CropListing.id).label("available_crop_listings"),
            func.count(func.distinct(CropListing.category)).label(
                "available_crop_categories"
            ),
            func.count(func.distinct(CropListing.farmer_id)).label("active_farmers"),
            func.coalesce(func.sum(CropListing.quantity), zero_qty).label(
                "available_crop_quantity"
            ),
        )
        .select_from(CropListing)
        .join(User, CropListing.farmer_id == User.id)
        .where(*_eligible_conditions())
    ).one()

    bp = buyer.buyer_profile
    return BuyerDashboardSummaryResponse(
        buyer_name=buyer.full_name,
        business_name=bp.business_name if bp is not None else None,
        business_type=bp.business_type if bp is not None else None,
        preferred_categories=(
            list(bp.preferred_categories) if bp is not None and bp.preferred_categories else []
        ),
        available_crop_listings=int(agg.available_crop_listings or 0),
        available_crop_categories=int(agg.available_crop_categories or 0),
        active_farmers=int(agg.active_farmers or 0),
        available_crop_quantity=Decimal(
            str(agg.available_crop_quantity or 0)
        ).quantize(Decimal("0.001")),
        category_breakdown=get_marketplace_categories(db),
        recent_crops=get_buyer_recent_crops(db, limit=6),
    )
