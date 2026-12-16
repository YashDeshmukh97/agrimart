from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import math

from fastapi import status
from sqlalchemy import (
    Date,
    Integer,
    Numeric,
    Text,
    and_,
    case,
    cast,
    func,
    literal,
    or_,
    select,
    text,
    union_all,
)
from sqlalchemy.orm import Session, aliased

from app.core.exceptions import AppException
from app.db.base import utc_now
from app.models.bid import Bid
from app.models.crop import CropListing
from app.models.order import Order
from app.models.user import BuyerProfile, FarmerProfile, User
from app.schemas.common import PaginatedResponse
from app.schemas.demand import (
    BuyerDemandInsightsResponse,
    BuyerPreferenceSummaryResponse,
    CategoryDemandResponse,
    CropDemandRowResponse,
    DemandAvailableFiltersResponse,
    DemandOverviewResponse,
    DemandSortBy,
    DemandTrendPointResponse,
    FarmerDemandMatchResponse,
    FarmerDemandSummaryResponse,
    LocationDemandResponse,
    RecentDemandActivityResponse,
    UnitVolumeResponse,
)
from app.services import marketplace_service

ACTIVE_BID_STATUSES = ("pending", "countered", "accepted")
ACTIVE_ORDER_STATUSES = (
    "placed",
    "confirmed",
    "processing",
    "ready_for_pickup",
    "dispatched",
    "delivered",
    "completed",
    "pending_confirmation",
    "packed",
    "in_transit",
)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _clean_filter(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped or stripped.lower() == "all":
        return None
    return stripped


def _resolve_date_window(
    period_days: int, date_from: date | None, date_to: date | None
) -> tuple[date, date, datetime, datetime]:
    today = utc_now().date()
    resolved_to = date_to or today
    resolved_from = date_from or (resolved_to - timedelta(days=period_days - 1))
    if resolved_from > resolved_to:
        raise AppException(
            detail="date_from cannot be later than date_to.",
            code="INVALID_FILTER_RANGE",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    if (resolved_to - resolved_from).days > 366:
        raise AppException(
            detail="Date range cannot exceed 366 days.",
            code="INVALID_FILTER_RANGE",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    start_dt = datetime.combine(resolved_from, time.min, tzinfo=timezone.utc)
    end_dt = datetime.combine(resolved_to + timedelta(days=1), time.min, tzinfo=timezone.utc)
    return resolved_from, resolved_to, start_dt, end_dt


def _utc_day_expr(db: Session, col):
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        return cast(func.timezone("UTC", col), Date)
    return func.date(col)


def _buyer_matches_category_expr(db: Session, category: str):
    cat_lower = category.strip().lower()
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        return text(
            "buyer_profiles.preferred_categories IS NOT NULL "
            "AND jsonb_typeof(buyer_profiles.preferred_categories) = 'array' "
            "AND EXISTS ("
            "SELECT 1 FROM jsonb_array_elements_text(buyer_profiles.preferred_categories) AS pref "
            "WHERE lower(pref) = :pref_cat)"
        ).bindparams(pref_cat=cat_lower)
    return text(
        "buyer_profiles.preferred_categories IS NOT NULL "
        "AND json_valid(buyer_profiles.preferred_categories) "
        "AND json_type(buyer_profiles.preferred_categories) = 'array' "
        "AND EXISTS ("
        "SELECT 1 FROM json_each(buyer_profiles.preferred_categories) AS pref "
        "WHERE lower(pref.value) = :pref_cat)"
    ).bindparams(pref_cat=cat_lower)


def _build_demand_events_cte(
    db: Session,
    *,
    crop_name: str | None,
    category: str | None,
    variety: str | None,
    state: str | None,
    district: str | None,
    start_dt: datetime,
    end_dt: datetime,
    now_utc: datetime,
):
    """
    Build a unified SQL CTE representing qualifying buyer demand signals without double-counting:
    - Open/accepted unconverted bids on eligible, clear, active crop listings.
    - Non-cancelled, non-disputed orders excluding flagged/under_review/archived listings.
    """
    seller_user = aliased(User)
    buyer_user = aliased(User)
    converted_order = aliased(Order)

    bid_conditions = [
        *marketplace_service._eligible_conditions(farmer_model=seller_user),
        Bid.listing_id.is_not(None),
        buyer_user.is_active.is_(True),
        converted_order.id.is_(None),
        or_(
            Bid.status == "accepted",
            and_(
                Bid.status.in_(("pending", "countered")),
                or_(Bid.expires_at.is_(None), Bid.expires_at > now_utc),
            ),
        ),
        Bid.created_at >= start_dt,
        Bid.created_at < end_dt,
    ]
    if crop_name:
        term = f"%{_escape_like(crop_name)}%"
        bid_conditions.append(
            or_(CropListing.crop_name.ilike(term), CropListing.variety.ilike(term))
        )
    if category:
        bid_conditions.append(func.lower(CropListing.category) == category.lower())
    if variety:
        bid_conditions.append(CropListing.variety.ilike(f"%{_escape_like(variety)}%"))
    if state:
        bid_conditions.append(func.lower(buyer_user.state) == state.lower())
    if district:
        bid_conditions.append(buyer_user.district.ilike(f"%{_escape_like(district)}%"))

    bid_select = (
        select(
            func.lower(CropListing.crop_name).label("crop_key"),
            CropListing.crop_name.label("crop_name"),
            func.lower(CropListing.category).label("category_key"),
            CropListing.category.label("category"),
            func.lower(CropListing.variety).label("variety_key"),
            CropListing.variety.label("variety"),
            CropListing.unit.label("unit"),
            buyer_user.id.label("buyer_id"),
            buyer_user.state.label("state"),
            buyer_user.district.label("district"),
            cast(literal(1), Integer).label("bid_cnt"),
            cast(literal(0), Integer).label("order_cnt"),
            cast(Bid.quantity_requested, Numeric(14, 3)).label("bid_qty"),
            cast(literal(0), Numeric(14, 3)).label("order_qty"),
            cast(Bid.offered_price_per_unit, Numeric(12, 2)).label("bid_price"),
            cast(literal(None), Numeric(12, 2)).label("order_price"),
            Bid.created_at.label("occurred_at"),
        )
        .select_from(Bid)
        .join(CropListing, Bid.listing_id == CropListing.id)
        .join(seller_user, CropListing.farmer_id == seller_user.id)
        .join(buyer_user, Bid.buyer_id == buyer_user.id)
        .outerjoin(converted_order, converted_order.bid_id == Bid.id)
        .where(*bid_conditions)
    )

    order_seller = aliased(User)
    order_buyer = aliased(User)
    order_listing = aliased(CropListing)

    order_category_expr = func.coalesce(
        order_listing.category, Order.crop_category, literal("Other")
    )
    order_variety_expr = func.coalesce(
        order_listing.variety, Order.crop_variety, literal("Standard")
    )

    order_conditions = [
        Order.status.in_(ACTIVE_ORDER_STATUSES),
        order_buyer.is_active.is_(True),
        or_(
            Order.listing_id.is_(None),
            and_(
                order_listing.moderation_status == "clear",
                order_listing.status != "archived",
                order_seller.is_active.is_(True),
            ),
        ),
        Order.created_at >= start_dt,
        Order.created_at < end_dt,
    ]
    if crop_name:
        term = f"%{_escape_like(crop_name)}%"
        order_conditions.append(or_(Order.crop_name.ilike(term), order_variety_expr.ilike(term)))
    if category:
        order_conditions.append(func.lower(order_category_expr) == category.lower())
    if variety:
        order_conditions.append(order_variety_expr.ilike(f"%{_escape_like(variety)}%"))
    if state:
        order_conditions.append(func.lower(Order.delivery_state) == state.lower())
    if district:
        order_conditions.append(Order.delivery_district.ilike(f"%{_escape_like(district)}%"))

    order_select = (
        select(
            func.lower(Order.crop_name).label("crop_key"),
            Order.crop_name.label("crop_name"),
            func.lower(order_category_expr).label("category_key"),
            order_category_expr.label("category"),
            func.lower(order_variety_expr).label("variety_key"),
            order_variety_expr.label("variety"),
            Order.unit.label("unit"),
            order_buyer.id.label("buyer_id"),
            Order.delivery_state.label("state"),
            Order.delivery_district.label("district"),
            cast(literal(0), Integer).label("bid_cnt"),
            cast(literal(1), Integer).label("order_cnt"),
            cast(literal(0), Numeric(14, 3)).label("bid_qty"),
            cast(Order.quantity, Numeric(14, 3)).label("order_qty"),
            cast(literal(None), Numeric(12, 2)).label("bid_price"),
            cast(Order.agreed_price_per_unit, Numeric(12, 2)).label("order_price"),
            Order.created_at.label("occurred_at"),
        )
        .select_from(Order)
        .join(order_buyer, Order.buyer_id == order_buyer.id)
        .outerjoin(order_listing, Order.listing_id == order_listing.id)
        .outerjoin(order_seller, order_listing.farmer_id == order_seller.id)
        .where(*order_conditions)
    )

    return union_all(bid_select, order_select).cte("demand_events")


def _build_filtered_buyer_conditions(
    db: Session,
    *,
    category: str | None,
    state: str | None,
    district: str | None,
) -> list:
    conditions = [User.role == "buyer", User.is_active.is_(True)]
    if state:
        conditions.append(func.lower(User.state) == state.lower())
    if district:
        conditions.append(User.district.ilike(f"%{_escape_like(district)}%"))
    if category:
        conditions.append(_buyer_matches_category_expr(db, category))
    return conditions


def _query_buyer_preferences_by_category(
    db: Session,
    *,
    category: str | None,
    state: str | None,
    district: str | None,
) -> dict[str, BuyerPreferenceSummaryResponse]:
    """Aggregate BuyerProfile preferred_categories entirely in SQL without Python truncation."""
    bind = db.get_bind()
    where_clauses = ["u.role = 'buyer'", "u.is_active = TRUE"]
    params: dict[str, str] = {}
    if state:
        where_clauses.append("lower(u.state) = :pref_state")
        params["pref_state"] = state.lower()
    if district:
        where_clauses.append("lower(u.district) LIKE :pref_dist ESCAPE '\\'")
        params["pref_dist"] = f"%{_escape_like(district.lower())}%"
    if category:
        where_clauses.append("lower(pref_val) = :pref_cat")
        params["pref_cat"] = category.lower()

    where_sql = " AND ".join(where_clauses)
    if bind is not None and bind.dialect.name == "postgresql":
        sql = text(
            f"""
            SELECT
                lower(pref_val) AS cat_key,
                MAX(pref_val) AS category_label,
                COUNT(DISTINCT u.id) AS buyer_count,
                STRING_AGG(DISTINCT bp.business_type, ',') AS btypes,
                STRING_AGG(DISTINCT u.state, ',') AS states
            FROM users u
            JOIN buyer_profiles bp ON bp.user_id = u.id
            CROSS JOIN LATERAL jsonb_array_elements_text(bp.preferred_categories) AS pref_val
            WHERE bp.preferred_categories IS NOT NULL
              AND jsonb_typeof(bp.preferred_categories) = 'array'
              AND {where_sql}
            GROUP BY lower(pref_val)
            ORDER BY buyer_count DESC, category_label ASC
            """
        )
    else:
        sql = text(
            f"""
            SELECT
                cat_key,
                MAX(pref_val) AS category_label,
                COUNT(DISTINCT uid) AS buyer_count,
                GROUP_CONCAT(DISTINCT business_type) AS btypes,
                GROUP_CONCAT(DISTINCT state) AS states
            FROM (
                SELECT
                    u.id AS uid,
                    lower(je.value) AS cat_key,
                    je.value AS pref_val,
                    bp.business_type AS business_type,
                    u.state AS state
                FROM users u
                JOIN buyer_profiles bp ON bp.user_id = u.id
                JOIN json_each(bp.preferred_categories) AS je
                WHERE bp.preferred_categories IS NOT NULL
                  AND json_valid(bp.preferred_categories)
                  AND json_type(bp.preferred_categories) = 'array'
                  AND u.role = 'buyer'
                  AND u.is_active = 1
                  {"AND lower(u.state) = :pref_state" if state else ""}
                  {"AND lower(u.district) LIKE :pref_dist ESCAPE '\\'" if district else ""}
                  {"AND lower(je.value) = :pref_cat" if category else ""}
            )
            GROUP BY cat_key
            ORDER BY buyer_count DESC, category_label ASC
            """
        )

    rows = db.execute(sql, params).all()
    results: dict[str, BuyerPreferenceSummaryResponse] = {}
    for row in rows:
        btypes = sorted({b.strip() for b in str(row.btypes or "").split(",") if b.strip()})
        states = sorted({s.strip() for s in str(row.states or "").split(",") if s.strip()})
        results[str(row.cat_key)] = BuyerPreferenceSummaryResponse(
            category=str(row.category_label),
            buyer_count=int(row.buyer_count or 0),
            business_types=btypes[:5],
            top_states=states[:4],
        )
    return results


def _count_eligible_supply_listings(
    db: Session,
    *,
    crop_name: str | None,
    category: str | None,
    variety: str | None,
    state: str | None,
    district: str | None,
) -> int:
    seller = aliased(User)
    conditions = [*marketplace_service._eligible_conditions(farmer_model=seller)]
    if crop_name:
        term = f"%{_escape_like(crop_name)}%"
        conditions.append(or_(CropListing.crop_name.ilike(term), CropListing.variety.ilike(term)))
    if category:
        conditions.append(func.lower(CropListing.category) == category.lower())
    if variety:
        conditions.append(CropListing.variety.ilike(f"%{_escape_like(variety)}%"))
    if state:
        conditions.append(func.lower(CropListing.state) == state.lower())
    if district:
        conditions.append(CropListing.district.ilike(f"%{_escape_like(district)}%"))

    return int(
        db.scalar(
            select(func.count(CropListing.id))
            .select_from(CropListing)
            .join(seller, CropListing.farmer_id == seller.id)
            .where(*conditions)
        )
        or 0
    )


def _compute_overview(
    db: Session,
    events_cte,
    *,
    period_days: int,
    date_from: date,
    date_to: date,
    registered_buyers_count: int,
    eligible_supply_listings: int,
) -> DemandOverviewResponse:
    agg = db.execute(
        select(
            func.count(func.distinct(events_cte.c.buyer_id)).label("qualifying_active_buyers"),
            func.coalesce(func.sum(events_cte.c.bid_cnt), 0).label("open_bid_count"),
            func.coalesce(func.sum(events_cte.c.order_cnt), 0).label("confirmed_order_count"),
        )
    ).one()

    unit_rows = db.execute(
        select(
            events_cte.c.unit,
            func.coalesce(func.sum(events_cte.c.bid_qty), 0).label("bid_qty"),
            func.coalesce(func.sum(events_cte.c.order_qty), 0).label("order_qty"),
        )
        .group_by(events_cte.c.unit)
        .order_by(events_cte.c.unit.asc())
    ).all()

    bid_volumes: list[UnitVolumeResponse] = []
    order_volumes: list[UnitVolumeResponse] = []
    for row in unit_rows:
        bq = Decimal(str(row.bid_qty or 0)).quantize(Decimal("0.001"))
        oq = Decimal(str(row.order_qty or 0)).quantize(Decimal("0.001"))
        if bq > 0:
            bid_volumes.append(UnitVolumeResponse(unit=row.unit, quantity=bq))
        if oq > 0:
            order_volumes.append(UnitVolumeResponse(unit=row.unit, quantity=oq))

    open_bids = int(agg.open_bid_count or 0)
    confirmed_orders = int(agg.confirmed_order_count or 0)
    data_sufficient = (open_bids + confirmed_orders) > 0

    return DemandOverviewResponse(
        period_days=period_days,
        date_from=date_from,
        date_to=date_to,
        qualifying_active_buyers=int(agg.qualifying_active_buyers or 0),
        registered_buyers_count=registered_buyers_count,
        open_bid_count=open_bids,
        confirmed_order_count=confirmed_orders,
        bid_volume_by_unit=bid_volumes,
        order_volume_by_unit=order_volumes,
        eligible_supply_listings=eligible_supply_listings,
        data_sufficient=data_sufficient,
        calculation_note=(
            "Confirmed orders and open unconverted bids are tracked separately by unit without double-counting "
            "converted bids. Flagged, under_review, archived, cancelled, rejected, withdrawn, and expired records are excluded."
        ),
    )


def _compute_farmer_matches(
    db: Session,
    current_user: User,
    *,
    start_dt: datetime,
    end_dt: datetime,
    now_utc: datetime,
) -> list[FarmerDemandMatchResponse]:
    if current_user.role != "farmer":
        return []

    crop_names = list(
        db.scalars(
            select(func.distinct(CropListing.crop_name)).where(
                CropListing.farmer_id == current_user.id,
                CropListing.status.in_(("active", "draft", "in_pool")),
                CropListing.moderation_status == "clear",
            )
        ).all()
    )
    active_listing_lower = {c.strip().lower() for c in crop_names if c and c.strip()}

    fp = db.get(FarmerProfile, current_user.id)
    profile_crops = (
        {str(c).strip().lower() for c in (fp.primary_crops or []) if str(c).strip()}
        if fp is not None
        else set()
    )

    target_names = sorted(active_listing_lower | profile_crops)
    events_cte = _build_demand_events_cte(
        db,
        crop_name=None,
        category=None,
        variety=None,
        state=None,
        district=None,
        start_dt=start_dt,
        end_dt=end_dt,
        now_utc=now_utc,
    )

    conditions = []
    if target_names:
        conditions.append(events_cte.c.crop_key.in_(target_names))
    if current_user.district:
        conditions.append(
            or_(
                func.lower(events_cte.c.district) == current_user.district.strip().lower(),
                func.lower(events_cte.c.state) == current_user.state.strip().lower(),
            )
        )

    stmt = (
        select(
            events_cte.c.crop_key,
            func.max(events_cte.c.crop_name).label("crop_name"),
            func.max(events_cte.c.category).label("category"),
            events_cte.c.unit,
            func.coalesce(func.sum(events_cte.c.bid_cnt), 0).label("open_bid_count"),
            func.coalesce(func.sum(events_cte.c.bid_qty), 0).label("open_bid_qty"),
            func.coalesce(func.sum(events_cte.c.order_cnt), 0).label("confirmed_order_count"),
            func.coalesce(func.sum(events_cte.c.order_qty), 0).label("confirmed_order_qty"),
            func.count(func.distinct(events_cte.c.buyer_id)).label("distinct_buyers"),
            func.avg(events_cte.c.bid_price).label("avg_bid_price"),
            func.avg(events_cte.c.order_price).label("avg_order_price"),
        )
    )
    if conditions:
        stmt = stmt.where(or_(*conditions))
    rows = db.execute(
        stmt.group_by(events_cte.c.crop_key, events_cte.c.category_key, events_cte.c.unit)
        .order_by(
            (func.sum(events_cte.c.order_cnt) * 2 + func.sum(events_cte.c.bid_cnt)).desc(),
            func.max(events_cte.c.occurred_at).desc(),
        )
        .limit(6)
    ).all()

    matches: list[FarmerDemandMatchResponse] = []
    for r in rows:
        key = str(r.crop_key or "")
        if key in active_listing_lower:
            reason = "active_listing_match"
        elif key in profile_crops:
            reason = "profile_crop_match"
        else:
            reason = "district_market_match"
        matches.append(
            FarmerDemandMatchResponse(
                crop_name=str(r.crop_name),
                category=str(r.category),
                unit=str(r.unit),
                match_reason=reason,
                open_bid_count=int(r.open_bid_count or 0),
                open_bid_quantity=Decimal(str(r.open_bid_qty or 0)).quantize(Decimal("0.001")),
                confirmed_order_count=int(r.confirmed_order_count or 0),
                confirmed_order_quantity=Decimal(str(r.confirmed_order_qty or 0)).quantize(Decimal("0.001")),
                distinct_active_buyers=int(r.distinct_buyers or 0),
                avg_bid_price=(
                    Decimal(str(r.avg_bid_price)).quantize(Decimal("0.01"))
                    if r.avg_bid_price is not None
                    else None
                ),
                avg_order_price=(
                    Decimal(str(r.avg_order_price)).quantize(Decimal("0.01"))
                    if r.avg_order_price is not None
                    else None
                ),
            )
        )
    return matches


def get_buyer_demand_insights(
    db: Session,
    current_user: User,
    *,
    crop_name: str | None = None,
    category: str | None = None,
    variety: str | None = None,
    state: str | None = None,
    district: str | None = None,
    period_days: int = 30,
    date_from: date | None = None,
    date_to: date | None = None,
    sort_by: DemandSortBy = "demand_score",
    page: int = 1,
    page_size: int = 10,
) -> BuyerDemandInsightsResponse:
    """Compute buyer demand analytics strictly in SQL from verified platform transactions and profiles."""
    norm_crop = _clean_filter(crop_name)
    norm_cat = _clean_filter(category)
    norm_variety = _clean_filter(variety)
    norm_state = _clean_filter(state)
    norm_district = _clean_filter(district)
    resolved_from, resolved_to, start_dt, end_dt = _resolve_date_window(
        period_days, date_from, date_to
    )
    now_utc = utc_now()

    events_cte = _build_demand_events_cte(
        db,
        crop_name=norm_crop,
        category=norm_cat,
        variety=norm_variety,
        state=norm_state,
        district=norm_district,
        start_dt=start_dt,
        end_dt=end_dt,
        now_utc=now_utc,
    )

    buyer_conds = _build_filtered_buyer_conditions(
        db, category=norm_cat, state=norm_state, district=norm_district
    )
    registered_buyers_count = int(
        db.scalar(
            select(func.count(func.distinct(User.id)))
            .select_from(User)
            .outerjoin(BuyerProfile, BuyerProfile.user_id == User.id)
            .where(*buyer_conds)
        )
        or 0
    )

    eligible_supply = _count_eligible_supply_listings(
        db,
        crop_name=norm_crop,
        category=norm_cat,
        variety=norm_variety,
        state=norm_state,
        district=norm_district,
    )
    overview = _compute_overview(
        db,
        events_cte,
        period_days=(resolved_to - resolved_from).days + 1,
        date_from=resolved_from,
        date_to=resolved_to,
        registered_buyers_count=registered_buyers_count,
        eligible_supply_listings=eligible_supply,
    )

    # SQL-level grouped crop demand + exact total count + SQL pagination
    bid_buyer_case = case((events_cte.c.bid_cnt == 1, events_cte.c.buyer_id), else_=None)
    order_buyer_case = case((events_cte.c.order_cnt == 1, events_cte.c.buyer_id), else_=None)
    demand_score_expr = (
        func.sum(events_cte.c.order_cnt) * 2 + func.sum(events_cte.c.bid_cnt)
    )

    grouped_sq = (
        select(
            events_cte.c.crop_key,
            events_cte.c.category_key,
            events_cte.c.variety_key,
            func.max(events_cte.c.crop_name).label("crop_name"),
            func.max(events_cte.c.category).label("category"),
            func.max(events_cte.c.variety).label("variety"),
            events_cte.c.unit.label("unit"),
            func.coalesce(func.sum(events_cte.c.bid_cnt), 0).label("open_bid_count"),
            func.coalesce(func.sum(events_cte.c.bid_qty), 0).label("open_bid_quantity"),
            func.avg(events_cte.c.bid_price).label("avg_bid_price"),
            func.count(func.distinct(bid_buyer_case)).label("active_bid_buyers"),
            func.coalesce(func.sum(events_cte.c.order_cnt), 0).label("confirmed_order_count"),
            func.coalesce(func.sum(events_cte.c.order_qty), 0).label("confirmed_order_quantity"),
            func.avg(events_cte.c.order_price).label("avg_order_price"),
            func.count(func.distinct(order_buyer_case)).label("active_order_buyers"),
            func.count(func.distinct(events_cte.c.buyer_id)).label("distinct_active_buyers"),
            func.max(events_cte.c.occurred_at).label("latest_activity_at"),
            demand_score_expr.label("demand_score"),
        )
        .group_by(
            events_cte.c.crop_key,
            events_cte.c.category_key,
            events_cte.c.variety_key,
            events_cte.c.unit,
        )
        .subquery("grouped_crop_demands")
    )

    total_crop_rows = int(
        db.scalar(select(func.count()).select_from(grouped_sq)) or 0
    )
    total_pages = max(1, math.ceil(total_crop_rows / page_size)) if total_crop_rows > 0 else 1

    sort_map = {
        "demand_score": (
            grouped_sq.c.demand_score.desc(),
            grouped_sq.c.latest_activity_at.desc(),
            grouped_sq.c.crop_name.asc(),
        ),
        "bids_desc": (
            grouped_sq.c.open_bid_count.desc(),
            grouped_sq.c.open_bid_quantity.desc(),
            grouped_sq.c.crop_name.asc(),
        ),
        "orders_desc": (
            grouped_sq.c.confirmed_order_count.desc(),
            grouped_sq.c.confirmed_order_quantity.desc(),
            grouped_sq.c.crop_name.asc(),
        ),
        "price_desc": (
            func.coalesce(grouped_sq.c.avg_order_price, grouped_sq.c.avg_bid_price, 0).desc(),
            grouped_sq.c.crop_name.asc(),
        ),
        "recent": (
            grouped_sq.c.latest_activity_at.desc(),
            grouped_sq.c.crop_name.asc(),
        ),
    }

    paginated_rows = db.execute(
        select(grouped_sq)
        .order_by(*sort_map[sort_by])
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    # Batch supply count per (crop_key, variety_key, unit) for displayed rows only (NO N+1!)
    supply_counts: dict[tuple[str, str, str], int] = {}
    if paginated_rows:
        supply_seller = aliased(User)
        supply_conds = [*marketplace_service._eligible_conditions(farmer_model=supply_seller)]
        if norm_state:
            supply_conds.append(func.lower(CropListing.state) == norm_state.lower())
        if norm_district:
            supply_conds.append(CropListing.district.ilike(f"%{_escape_like(norm_district)}%"))
        row_tuples = [
            and_(
                func.lower(CropListing.crop_name) == r.crop_key,
                func.lower(CropListing.variety) == r.variety_key,
                CropListing.unit == r.unit,
            )
            for r in paginated_rows
        ]
        supply_conds.append(or_(*row_tuples))
        sup_rows = db.execute(
            select(
                func.lower(CropListing.crop_name).label("ck"),
                func.lower(CropListing.variety).label("vk"),
                CropListing.unit.label("unit"),
                func.count(CropListing.id).label("cnt"),
            )
            .select_from(CropListing)
            .join(supply_seller, CropListing.farmer_id == supply_seller.id)
            .where(*supply_conds)
            .group_by(func.lower(CropListing.crop_name), func.lower(CropListing.variety), CropListing.unit)
        ).all()
        for sr in sup_rows:
            supply_counts[(str(sr.ck), str(sr.vk), str(sr.unit))] = int(sr.cnt or 0)

    crop_demand_items: list[CropDemandRowResponse] = []
    for r in paginated_rows:
        sup_cnt = supply_counts.get((str(r.crop_key), str(r.variety_key), str(r.unit)), 0)
        signals = int(r.open_bid_count or 0) + int(r.confirmed_order_count or 0)
        ratio = round(signals / sup_cnt, 2) if sup_cnt > 0 else None
        crop_demand_items.append(
            CropDemandRowResponse(
                crop_name=str(r.crop_name),
                category=str(r.category),
                variety=str(r.variety),
                unit=str(r.unit),
                open_bid_count=int(r.open_bid_count or 0),
                open_bid_quantity=Decimal(str(r.open_bid_quantity or 0)).quantize(Decimal("0.001")),
                avg_bid_price=(
                    Decimal(str(r.avg_bid_price)).quantize(Decimal("0.01"))
                    if r.avg_bid_price is not None
                    else None
                ),
                active_bid_buyers=int(r.active_bid_buyers or 0),
                confirmed_order_count=int(r.confirmed_order_count or 0),
                confirmed_order_quantity=Decimal(str(r.confirmed_order_quantity or 0)).quantize(
                    Decimal("0.001")
                ),
                avg_order_price=(
                    Decimal(str(r.avg_order_price)).quantize(Decimal("0.01"))
                    if r.avg_order_price is not None
                    else None
                ),
                active_order_buyers=int(r.active_order_buyers or 0),
                distinct_active_buyers=int(r.distinct_active_buyers or 0),
                matching_supply_listings=sup_cnt,
                demand_supply_ratio=ratio,
                latest_activity_at=r.latest_activity_at,
            )
        )

    # Buyer preferences aggregated strictly in SQL
    pref_by_cat = _query_buyer_preferences_by_category(
        db, category=norm_cat, state=norm_state, district=norm_district
    )

    # Category demand summary
    cat_agg_rows = db.execute(
        select(
            events_cte.c.category_key,
            func.max(events_cte.c.category).label("category"),
            func.coalesce(func.sum(events_cte.c.bid_cnt), 0).label("open_bid_count"),
            func.coalesce(func.sum(events_cte.c.order_cnt), 0).label("confirmed_order_count"),
            func.count(func.distinct(events_cte.c.buyer_id)).label("distinct_buyers"),
        )
        .group_by(events_cte.c.category_key)
        .order_by(
            (func.sum(events_cte.c.order_cnt) * 2 + func.sum(events_cte.c.bid_cnt)).desc(),
            func.max(events_cte.c.category).asc(),
        )
    ).all()

    cat_unit_rows = db.execute(
        select(
            events_cte.c.category_key,
            events_cte.c.unit,
            func.coalesce(func.sum(events_cte.c.bid_qty), 0).label("bid_qty"),
            func.coalesce(func.sum(events_cte.c.order_qty), 0).label("order_qty"),
        )
        .group_by(events_cte.c.category_key, events_cte.c.unit)
        .order_by(events_cte.c.unit.asc())
    ).all()

    cat_bid_vols: dict[str, list[UnitVolumeResponse]] = {}
    cat_order_vols: dict[str, list[UnitVolumeResponse]] = {}
    for ur in cat_unit_rows:
        ck = str(ur.category_key)
        bq = Decimal(str(ur.bid_qty or 0)).quantize(Decimal("0.001"))
        oq = Decimal(str(ur.order_qty or 0)).quantize(Decimal("0.001"))
        if bq > 0:
            cat_bid_vols.setdefault(ck, []).append(UnitVolumeResponse(unit=ur.unit, quantity=bq))
        if oq > 0:
            cat_order_vols.setdefault(ck, []).append(UnitVolumeResponse(unit=ur.unit, quantity=oq))

    popular_categories: list[CategoryDemandResponse] = []
    seen_cat_keys: set[str] = set()
    for cr in cat_agg_rows:
        ck = str(cr.category_key)
        seen_cat_keys.add(ck)
        pref = pref_by_cat.get(ck)
        popular_categories.append(
            CategoryDemandResponse(
                category=str(cr.category),
                open_bid_count=int(cr.open_bid_count or 0),
                confirmed_order_count=int(cr.confirmed_order_count or 0),
                distinct_active_buyers=int(cr.distinct_buyers or 0),
                preferred_buyer_profiles=pref.buyer_count if pref else 0,
                bid_volume_by_unit=cat_bid_vols.get(ck, []),
                order_volume_by_unit=cat_order_vols.get(ck, []),
            )
        )
    # Include buyer preference-only categories if transactional records aren't present yet (and not filtered to another crop)
    if not norm_crop and not norm_variety:
        for ck, pref in pref_by_cat.items():
            if ck not in seen_cat_keys:
                popular_categories.append(
                    CategoryDemandResponse(
                        category=pref.category,
                        open_bid_count=0,
                        confirmed_order_count=0,
                        distinct_active_buyers=0,
                        preferred_buyer_profiles=pref.buyer_count,
                        bid_volume_by_unit=[],
                        order_volume_by_unit=[],
                    )
                )
    popular_categories = popular_categories[:10]

    # Location distribution in SQL
    loc_rows = db.execute(
        select(
            func.lower(events_cte.c.state).label("state_key"),
            func.lower(events_cte.c.district).label("dist_key"),
            func.max(events_cte.c.state).label("state"),
            func.max(events_cte.c.district).label("district"),
            func.coalesce(func.sum(events_cte.c.bid_cnt), 0).label("open_bid_count"),
            func.coalesce(func.sum(events_cte.c.order_cnt), 0).label("confirmed_order_count"),
            func.count(func.distinct(events_cte.c.buyer_id)).label("distinct_buyers"),
        )
        .group_by(func.lower(events_cte.c.state), func.lower(events_cte.c.district))
        .order_by(
            (func.sum(events_cte.c.order_cnt) * 2 + func.sum(events_cte.c.bid_cnt)).desc(),
            func.max(events_cte.c.state).asc(),
            func.max(events_cte.c.district).asc(),
        )
        .limit(10)
    ).all()

    reg_loc_rows = db.execute(
        select(
            func.lower(User.state).label("state_key"),
            func.lower(User.district).label("dist_key"),
            func.max(User.state).label("state"),
            func.max(User.district).label("district"),
            func.count(func.distinct(User.id)).label("buyer_profiles"),
        )
        .select_from(User)
        .outerjoin(BuyerProfile, BuyerProfile.user_id == User.id)
        .where(*buyer_conds)
        .group_by(func.lower(User.state), func.lower(User.district))
        .order_by(func.count(func.distinct(User.id)).desc())
        .limit(20)
    ).all()
    reg_loc_map = {
        (str(r.state_key), str(r.dist_key)): (str(r.state), str(r.district), int(r.buyer_profiles or 0))
        for r in reg_loc_rows
    }

    top_crop_loc_map: dict[tuple[str, str], list[str]] = {}
    if loc_rows:
        loc_weight_expr = func.sum(events_cte.c.order_cnt) * 2 + func.sum(events_cte.c.bid_cnt)
        loc_crop_rows = db.execute(
            select(
                func.lower(events_cte.c.state).label("sk"),
                func.lower(events_cte.c.district).label("dk"),
                events_cte.c.crop_name,
                loc_weight_expr.label("w"),
            )
            .group_by(
                func.lower(events_cte.c.state),
                func.lower(events_cte.c.district),
                events_cte.c.crop_name,
            )
            .order_by(loc_weight_expr.desc())
        ).all()
        for lcr in loc_crop_rows:
            k = (str(lcr.sk), str(lcr.dk))
            lst = top_crop_loc_map.setdefault(k, [])
            if str(lcr.crop_name) not in lst and len(lst) < 3:
                lst.append(str(lcr.crop_name))

    location_distribution: list[LocationDemandResponse] = []
    seen_locs: set[tuple[str, str]] = set()
    for lr in loc_rows:
        lk = (str(lr.state_key), str(lr.dist_key))
        seen_locs.add(lk)
        reg_cnt = reg_loc_map.get(lk, ("", "", 0))[2]
        location_distribution.append(
            LocationDemandResponse(
                state=str(lr.state),
                district=str(lr.district),
                open_bid_count=int(lr.open_bid_count or 0),
                confirmed_order_count=int(lr.confirmed_order_count or 0),
                distinct_active_buyers=int(lr.distinct_buyers or 0),
                registered_buyer_profiles=reg_cnt,
                top_crops=top_crop_loc_map.get(lk, []),
            )
        )
    if not norm_crop and not norm_variety:
        for lk, (st, dist, reg_cnt) in reg_loc_map.items():
            if lk not in seen_locs and len(location_distribution) < 10:
                location_distribution.append(
                    LocationDemandResponse(
                        state=st,
                        district=dist,
                        open_bid_count=0,
                        confirmed_order_count=0,
                        distinct_active_buyers=0,
                        registered_buyer_profiles=reg_cnt,
                        top_crops=[],
                    )
                )

    # Trend series in SQL
    day_col = _utc_day_expr(db, events_cte.c.occurred_at)
    trend_rows = db.execute(
        select(
            day_col.label("activity_day"),
            func.coalesce(func.sum(events_cte.c.bid_cnt), 0).label("open_bid_count"),
            func.coalesce(func.sum(events_cte.c.order_cnt), 0).label("confirmed_order_count"),
            func.count(func.distinct(events_cte.c.buyer_id)).label("active_buyers"),
        )
        .group_by(day_col)
        .order_by(day_col.asc())
    ).all()
    trend = [
        DemandTrendPointResponse(
            date=(
                r.activity_day.isoformat()
                if hasattr(r.activity_day, "isoformat")
                else str(r.activity_day)
            ),
            open_bid_count=int(r.open_bid_count or 0),
            confirmed_order_count=int(r.confirmed_order_count or 0),
            active_buyers=int(r.active_buyers or 0),
        )
        for r in trend_rows
        if r.activity_day is not None
    ]

    # Recent anonymized buyer activity (zero PII: only buyer business_type, crop, district/state, qty, price)
    act_rows = db.execute(
        select(
            events_cte.c.crop_name,
            events_cte.c.category,
            events_cte.c.variety,
            events_cte.c.unit,
            events_cte.c.state,
            events_cte.c.district,
            events_cte.c.bid_cnt,
            events_cte.c.bid_qty,
            events_cte.c.order_qty,
            events_cte.c.bid_price,
            events_cte.c.order_price,
            events_cte.c.occurred_at,
            BuyerProfile.business_type,
        )
        .select_from(events_cte)
        .outerjoin(BuyerProfile, BuyerProfile.user_id == events_cte.c.buyer_id)
        .order_by(events_cte.c.occurred_at.desc())
        .limit(12)
    ).all()

    recent_activity: list[RecentDemandActivityResponse] = []
    for ar in act_rows:
        is_bid = int(ar.bid_cnt or 0) == 1
        qty = Decimal(str(ar.bid_qty if is_bid else ar.order_qty)).quantize(Decimal("0.001"))
        price = Decimal(
            str((ar.bid_price if is_bid else ar.order_price) or 0)
        ).quantize(Decimal("0.01"))
        recent_activity.append(
            RecentDemandActivityResponse(
                signal_type="open_bid" if is_bid else "confirmed_order",
                crop_name=str(ar.crop_name),
                category=str(ar.category),
                variety=str(ar.variety),
                quantity=qty,
                unit=str(ar.unit),
                price_per_unit=price,
                state=str(ar.state),
                district=str(ar.district),
                buyer_business_type=str(ar.business_type) if ar.business_type else None,
                occurred_at=ar.occurred_at,
            )
        )

    farmer_matches = _compute_farmer_matches(
        db, current_user, start_dt=start_dt, end_dt=end_dt, now_utc=now_utc
    )

    # Filter option discovery (from active buyer profiles & clear marketplace listings)
    seller_f = aliased(User)
    cat_vals = {
        str(c)
        for c in db.scalars(
            select(func.distinct(CropListing.category))
            .select_from(CropListing)
            .join(seller_f, CropListing.farmer_id == seller_f.id)
            .where(*marketplace_service._eligible_conditions(farmer_model=seller_f))
        ).all()
        if c
    } | {p.category for p in pref_by_cat.values() if p.category} | {
        c.category for c in popular_categories if c.category
    }

    state_vals = {
        str(s)
        for s in db.scalars(
            select(func.distinct(User.state)).where(User.role == "buyer", User.is_active.is_(True))
        ).all()
        if s
    } | {l.state for l in location_distribution if l.state}

    dist_vals = {
        str(d)
        for d in db.scalars(
            select(func.distinct(User.district)).where(User.role == "buyer", User.is_active.is_(True))
        ).all()
        if d
    } | {l.district for l in location_distribution if l.district}

    return BuyerDemandInsightsResponse(
        overview=overview,
        crop_demands=PaginatedResponse(
            items=crop_demand_items,
            total=total_crop_rows,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
        popular_categories=popular_categories,
        location_distribution=location_distribution,
        trend=trend,
        buyer_preferences=list(pref_by_cat.values())[:10],
        recent_activity=recent_activity,
        farmer_matches=farmer_matches,
        available_filters=DemandAvailableFiltersResponse(
            categories=sorted(cat_vals),
            states=sorted(state_vals),
            districts=sorted(dist_vals),
        ),
    )


def get_farmer_demand_summary(
    db: Session, current_user: User, period_days: int = 30
) -> FarmerDemandSummaryResponse:
    """Return a concise Farmer Dashboard demand overview backed by real SQL queries."""
    full = get_buyer_demand_insights(
        db,
        current_user,
        period_days=period_days,
        page=1,
        page_size=5,
    )
    return FarmerDemandSummaryResponse(
        overview=full.overview,
        top_categories=full.popular_categories[:4],
        farmer_matches=full.farmer_matches[:4],
        has_sufficient_data=full.overview.data_sufficient,
    )
