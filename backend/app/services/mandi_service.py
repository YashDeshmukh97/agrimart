import csv
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import io
import math
import time
from typing import Any
from uuid import UUID

from fastapi import status
import httpx
from sqlalchemy import case, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.exceptions import AppException
from app.core.logging import logger
from app.db.base import utc_now
from app.models.mandi import Mandi, MandiPrice, PriceAlert
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.mandi import (
    CSVImportRowReport,
    CSVImportSummaryResponse,
    DataGovSyncRequest,
    DataGovSyncResponse,
    FreshnessStatus,
    MandiComparisonItemResponse,
    MandiCreateRequest,
    MandiPriceCreateRequest,
    MandiPriceResponse,
    MandiPriceSortBy,
    MandiPriceSummaryResponse,
    MandiResponse,
    MandiSortBy,
    MandiTrendPointResponse,
    PriceAlertCreateRequest,
    PriceAlertListResponse,
    PriceAlertResponse,
    PriceAlertUpdateRequest,
)
from app.services import audit_service

AUTO_ALERT_STATUS_NOTE = (
    "Price alerts are stored in PostgreSQL, but automated background alert evaluation "
    "and notifications are not active yet."
)
MAX_CSV_BYTES = 2 * 1024 * 1024  # 2 MB
REQUIRED_CSV_HEADERS = {
    "mandi_name",
    "state",
    "district",
    "crop_name",
    "category",
    "min_price",
    "modal_price",
    "max_price",
    "recorded_date",
}


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _normalize_text(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(value.strip().split())


def _normalize_title(value: str | None) -> str:
    cleaned = _normalize_text(value)
    return cleaned.title() if cleaned else ""


def _infer_category(commodity: str) -> str:
    c = commodity.lower()
    if any(k in c for k in ("onion", "tomato", "potato", "brinjal", "cabbage", "cauliflower", "okra", "peas", "carrot")):
        return "Vegetables"
    if any(k in c for k in ("wheat", "rice", "paddy", "maize", "bajra", "jowar", "barley")):
        return "Grains"
    if any(k in c for k in ("gram", "tur", "arhar", "moong", "urad", "lentil", "chana", "dal")):
        return "Pulses"
    if any(k in c for k in ("soybean", "soyabean", "groundnut", "mustard", "sunflower", "sesame")):
        return "Oilseeds"
    if any(k in c for k in ("turmeric", "chilli", "garlic", "ginger", "coriander", "cumin", "pepper")):
        return "Spices"
    if any(k in c for k in ("mango", "banana", "apple", "grape", "pomegranate", "orange", "papaya")):
        return "Fruits"
    if any(k in c for k in ("cotton", "sugarcane", "jute", "tobacco")):
        return "Cash Crops"
    return "Agricultural Produce"


def _parse_date_flexible(raw: str) -> date | None:
    cleaned = _normalize_text(raw)
    if not cleaned:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


_MANDI_IMPORT_ADVISORY_LOCK_KEY = 41009001


def _acquire_mandi_write_lock(db: Session) -> None:
    """Serialize concurrent mandi/price upserts in PostgreSQL within the transaction."""
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(:key)"),
            {"key": _MANDI_IMPORT_ADVISORY_LOCK_KEY},
        )


def compute_freshness(
    recorded_date: date | None,
    *,
    is_demo: bool = False,
    reference_date: date | None = None,
) -> tuple[int | None, FreshnessStatus]:
    """Classify mandi price freshness deterministically from recorded_date."""
    if recorded_date is None:
        return None, "UNAVAILABLE"
    today = reference_date or date.today()
    age_days = max(0, (today - recorded_date).days)
    if is_demo:
        return age_days, "DEMO"
    if age_days <= 2:
        return age_days, "FRESH"
    if age_days <= 7:
        return age_days, "RECENT"
    return age_days, "STALE"


def _to_price_response(price: MandiPrice, mandi: Mandi) -> MandiPriceResponse:
    age_days, freshness = compute_freshness(price.recorded_date, is_demo=bool(price.is_demo))
    return MandiPriceResponse(
        id=price.id,
        mandi_id=mandi.id,
        mandi_name=mandi.name,
        market_code=mandi.market_code,
        state=mandi.state,
        district=mandi.district,
        crop_name=price.crop_name,
        category=price.category,
        variety=price.variety,
        min_price=price.min_price,
        modal_price=price.modal_price,
        max_price=price.max_price,
        unit=price.unit,
        arrival_quantity_tonnes=price.arrival_quantity_tonnes,
        recorded_date=price.recorded_date,
        source=price.source,
        source_reference=price.source_reference,
        fetched_at=price.fetched_at,
        created_by_id=price.created_by_id,
        is_demo=bool(price.is_demo),
        age_days=age_days,
        freshness_status=freshness,
        created_at=price.created_at,
    )


def _to_alert_response(alert: PriceAlert) -> PriceAlertResponse:
    return PriceAlertResponse(
        id=alert.id,
        user_id=alert.user_id,
        mandi_id=alert.mandi_id,
        mandi_name=alert.mandi.name if alert.mandi is not None else None,
        crop_name=alert.crop_name,
        variety=alert.variety,
        state=alert.state,
        district=alert.district,
        target_price=alert.target_price,
        condition=alert.condition,  # type: ignore[arg-type]
        note=alert.note,
        is_active=alert.is_active,
        last_triggered_at=alert.last_triggered_at,
        created_at=alert.created_at,
        updated_at=alert.updated_at,
    )


def list_mandis(
    db: Session,
    *,
    search: str | None = None,
    state: str | None = None,
    district: str | None = None,
    is_active: bool | None = True,
    sort_by: MandiSortBy = "name_asc",
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[MandiResponse]:
    conditions = []
    if is_active is not None:
        conditions.append(Mandi.is_active.is_(is_active))
    if search and search.strip():
        pat = f"%{_escape_like(search.strip())}%"
        conditions.append(
            or_(
                Mandi.name.ilike(pat),
                Mandi.market_code.ilike(pat),
                Mandi.district.ilike(pat),
            )
        )
    if state and state.strip():
        conditions.append(Mandi.state.ilike(f"%{_escape_like(state.strip())}%"))
    if district and district.strip():
        conditions.append(Mandi.district.ilike(f"%{_escape_like(district.strip())}%"))

    sort_map = {
        "name_asc": (Mandi.name.asc(), Mandi.id.asc()),
        "name_desc": (Mandi.name.desc(), Mandi.id.desc()),
        "newest": (Mandi.created_at.desc(), Mandi.id.desc()),
    }

    total = int(db.scalar(select(func.count(Mandi.id)).where(*conditions)) or 0)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    rows = db.scalars(
        select(Mandi)
        .where(*conditions)
        .order_by(*sort_map[sort_by])
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse[MandiResponse](
        items=[MandiResponse.model_validate(m) for m in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def create_mandi(
    db: Session,
    *,
    admin: User,
    payload: MandiCreateRequest,
) -> MandiResponse:
    name = _normalize_text(payload.name)
    state = _normalize_title(payload.state)
    district = _normalize_title(payload.district)
    code = _normalize_text(payload.market_code).upper() or None
    _acquire_mandi_write_lock(db)

    if code is not None:
        existing_code = db.scalar(select(Mandi).where(func.upper(Mandi.market_code) == code))
        if existing_code is not None:
            raise AppException(
                detail=f"A mandi with market_code '{code}' already exists.",
                code="MANDI_CODE_EXISTS",
                status_code=status.HTTP_409_CONFLICT,
            )

    existing = db.scalar(
        select(Mandi).where(
            func.lower(Mandi.name) == name.lower(),
            func.lower(Mandi.state) == state.lower(),
            func.lower(Mandi.district) == district.lower(),
        )
    )
    if existing is not None:
        raise AppException(
            detail=f"Mandi '{name}' in {district}, {state} already exists.",
            code="MANDI_EXISTS",
            status_code=status.HTTP_409_CONFLICT,
        )

    mandi = Mandi(
        name=name,
        market_code=code,
        state=state,
        district=district,
        latitude=payload.latitude,
        longitude=payload.longitude,
        operating_days=_normalize_text(payload.operating_days) or "Mon-Sat",
        is_active=payload.is_active,
    )
    db.add(mandi)
    db.flush()
    audit_service.record_admin_audit(
        db,
        admin_id=admin.id,
        action="mandi_create",
        target_type="mandi",
        target_id=mandi.id,
        details={"name": mandi.name, "state": mandi.state, "district": mandi.district},
    )
    db.commit()
    db.refresh(mandi)
    return MandiResponse.model_validate(mandi)


def _get_or_create_mandi(
    db: Session,
    *,
    name: str,
    state: str,
    district: str,
    market_code: str | None = None,
) -> Mandi:
    norm_name = _normalize_text(name)
    norm_state = _normalize_title(state)
    norm_district = _normalize_title(district)
    norm_code = _normalize_text(market_code).upper() or None

    if norm_code:
        by_code = db.scalar(select(Mandi).where(func.upper(Mandi.market_code) == norm_code))
        if by_code is not None:
            return by_code

    existing = db.scalar(
        select(Mandi).where(
            func.lower(Mandi.name) == norm_name.lower(),
            func.lower(Mandi.state) == norm_state.lower(),
            func.lower(Mandi.district) == norm_district.lower(),
        )
    )
    if existing is not None:
        return existing

    mandi = Mandi(
        name=norm_name,
        market_code=norm_code,
        state=norm_state,
        district=norm_district,
        operating_days="Mon-Sat",
        is_active=True,
    )
    try:
        with db.begin_nested():
            db.add(mandi)
            db.flush()
    except IntegrityError:
        if norm_code:
            by_code = db.scalar(select(Mandi).where(func.upper(Mandi.market_code) == norm_code))
            if by_code is not None:
                return by_code
        existing = db.scalar(
            select(Mandi).where(
                func.lower(Mandi.name) == norm_name.lower(),
                func.lower(Mandi.state) == norm_state.lower(),
                func.lower(Mandi.district) == norm_district.lower(),
            )
        )
        if existing is not None:
            return existing
        raise
    return mandi


def list_mandi_prices(
    db: Session,
    *,
    crop_name: str | None = None,
    variety: str | None = None,
    mandi_id: UUID | None = None,
    mandi_name: str | None = None,
    state: str | None = None,
    district: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    include_demo: bool = True,
    freshness: FreshnessStatus | None = None,
    sort_by: MandiPriceSortBy = "date_desc",
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[MandiPriceResponse]:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise AppException(
            detail="date_from cannot be later than date_to.",
            code="INVALID_FILTER_RANGE",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    conditions = [Mandi.is_active.is_(True)]
    if not include_demo:
        conditions.append(MandiPrice.is_demo.is_(False))
    if crop_name and crop_name.strip():
        conditions.append(
            MandiPrice.crop_name.ilike(f"%{_escape_like(crop_name.strip())}%")
        )
    if variety and variety.strip():
        conditions.append(MandiPrice.variety.ilike(f"%{_escape_like(variety.strip())}%"))
    if mandi_id is not None:
        conditions.append(MandiPrice.mandi_id == mandi_id)
    if mandi_name and mandi_name.strip():
        conditions.append(Mandi.name.ilike(f"%{_escape_like(mandi_name.strip())}%"))
    if state and state.strip():
        conditions.append(Mandi.state.ilike(f"%{_escape_like(state.strip())}%"))
    if district and district.strip():
        conditions.append(Mandi.district.ilike(f"%{_escape_like(district.strip())}%"))
    if date_from is not None:
        conditions.append(MandiPrice.recorded_date >= date_from)
    if date_to is not None:
        conditions.append(MandiPrice.recorded_date <= date_to)

    today = date.today()
    if freshness == "DEMO":
        conditions.append(MandiPrice.is_demo.is_(True))
    elif freshness == "FRESH":
        conditions.append(MandiPrice.is_demo.is_(False))
        conditions.append(MandiPrice.recorded_date >= date.fromordinal(today.toordinal() - 2))
    elif freshness == "RECENT":
        conditions.append(MandiPrice.is_demo.is_(False))
        conditions.append(MandiPrice.recorded_date <= date.fromordinal(today.toordinal() - 3))
        conditions.append(MandiPrice.recorded_date >= date.fromordinal(today.toordinal() - 7))
    elif freshness == "STALE":
        conditions.append(MandiPrice.is_demo.is_(False))
        conditions.append(MandiPrice.recorded_date < date.fromordinal(today.toordinal() - 7))

    sort_map = {
        "date_desc": (MandiPrice.recorded_date.desc(), MandiPrice.is_demo.asc(), MandiPrice.created_at.desc()),
        "date_asc": (MandiPrice.recorded_date.asc(), MandiPrice.created_at.asc()),
        "modal_asc": (MandiPrice.modal_price.asc(), MandiPrice.recorded_date.desc()),
        "modal_desc": (MandiPrice.modal_price.desc(), MandiPrice.recorded_date.desc()),
    }

    total = int(
        db.scalar(
            select(func.count(MandiPrice.id))
            .select_from(MandiPrice)
            .join(Mandi, MandiPrice.mandi_id == Mandi.id)
            .where(*conditions)
        )
        or 0
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    rows = db.execute(
        select(MandiPrice, Mandi)
        .join(Mandi, MandiPrice.mandi_id == Mandi.id)
        .where(*conditions)
        .order_by(*sort_map[sort_by])
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse[MandiPriceResponse](
        items=[_to_price_response(price, mandi) for price, mandi in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_mandi_price_summary(
    db: Session,
    *,
    crop_name: str | None = None,
    district: str | None = None,
    include_demo: bool = True,
) -> MandiPriceSummaryResponse:
    total_mandis = int(db.scalar(select(func.count(Mandi.id)).where(Mandi.is_active.is_(True))) or 0)

    base_conds = [Mandi.is_active.is_(True)]
    if not include_demo:
        base_conds.append(MandiPrice.is_demo.is_(False))

    total_records = int(
        db.scalar(
            select(func.count(MandiPrice.id))
            .select_from(MandiPrice)
            .join(Mandi, MandiPrice.mandi_id == Mandi.id)
            .where(*base_conds)
        )
        or 0
    )
    verified_records = int(
        db.scalar(
            select(func.count(MandiPrice.id))
            .select_from(MandiPrice)
            .join(Mandi, MandiPrice.mandi_id == Mandi.id)
            .where(Mandi.is_active.is_(True), MandiPrice.is_demo.is_(False))
        )
        or 0
    )

    filter_conds = list(base_conds)
    if crop_name and crop_name.strip():
        filter_conds.append(MandiPrice.crop_name.ilike(f"%{_escape_like(crop_name.strip())}%"))
    if district and district.strip():
        filter_conds.append(Mandi.district.ilike(f"%{_escape_like(district.strip())}%"))

    latest_rows = db.execute(
        select(MandiPrice, Mandi)
        .join(Mandi, MandiPrice.mandi_id == Mandi.id)
        .where(*filter_conds)
        .order_by(
            MandiPrice.is_demo.asc(),
            MandiPrice.recorded_date.desc(),
            MandiPrice.created_at.desc(),
        )
        .limit(8)
    ).all()

    latest_prices = [_to_price_response(p, m) for p, m in latest_rows]
    top_row = latest_prices[0] if latest_prices else None
    summary_freshness: FreshnessStatus = (
        top_row.freshness_status if top_row is not None else "UNAVAILABLE"
    )
    latest_date = top_row.recorded_date if top_row is not None else None

    trend: list[MandiTrendPointResponse] = []
    comparison: list[MandiComparisonItemResponse] = []
    if top_row is not None:
        target_crop = crop_name.strip() if crop_name and crop_name.strip() else top_row.crop_name
        target_mandi_id = top_row.mandi_id
        trend_rows = db.execute(
            select(MandiPrice, Mandi)
            .join(Mandi, MandiPrice.mandi_id == Mandi.id)
            .where(
                *base_conds,
                MandiPrice.mandi_id == target_mandi_id,
                func.lower(MandiPrice.crop_name) == target_crop.lower(),
            )
            .order_by(MandiPrice.recorded_date.desc())
            .limit(14)
        ).all()
        for p, m in reversed(trend_rows):
            _, fstatus = compute_freshness(p.recorded_date, is_demo=bool(p.is_demo))
            trend.append(
                MandiTrendPointResponse(
                    recorded_date=p.recorded_date,
                    mandi_name=m.name,
                    district=m.district,
                    crop_name=p.crop_name,
                    variety=p.variety,
                    min_price=p.min_price,
                    modal_price=p.modal_price,
                    max_price=p.max_price,
                    unit=p.unit,
                    source=p.source,
                    is_demo=bool(p.is_demo),
                    freshness_status=fstatus,
                )
            )

        comp_candidates = db.execute(
            select(MandiPrice, Mandi)
            .join(Mandi, MandiPrice.mandi_id == Mandi.id)
            .where(*base_conds, func.lower(MandiPrice.crop_name) == target_crop.lower())
            .order_by(MandiPrice.is_demo.asc(), MandiPrice.recorded_date.desc())
            .limit(30)
        ).all()
        seen_mandis: set[UUID] = set()
        for p, m in comp_candidates:
            if m.id in seen_mandis:
                continue
            seen_mandis.add(m.id)
            age_d, fstatus = compute_freshness(p.recorded_date, is_demo=bool(p.is_demo))
            comparison.append(
                MandiComparisonItemResponse(
                    mandi_id=m.id,
                    mandi_name=m.name,
                    district=m.district,
                    state=m.state,
                    crop_name=p.crop_name,
                    modal_price=p.modal_price,
                    min_price=p.min_price,
                    max_price=p.max_price,
                    unit=p.unit,
                    arrival_quantity_tonnes=p.arrival_quantity_tonnes,
                    recorded_date=p.recorded_date,
                    source=p.source,
                    is_demo=bool(p.is_demo),
                    age_days=age_d,
                    freshness_status=fstatus,
                )
            )
            if len(comparison) >= 8:
                break

    crops_list = [
        str(c)
        for c in db.scalars(
            select(MandiPrice.crop_name)
            .join(Mandi, MandiPrice.mandi_id == Mandi.id)
            .where(*base_conds)
            .distinct()
            .order_by(MandiPrice.crop_name.asc())
        ).all()
    ]
    districts_list = [
        str(d)
        for d in db.scalars(
            select(Mandi.district)
            .where(Mandi.is_active.is_(True))
            .distinct()
            .order_by(Mandi.district.asc())
        ).all()
    ]

    return MandiPriceSummaryResponse(
        data_gov_configured=settings.is_data_gov_configured,
        total_mandis=total_mandis,
        total_price_records=total_records,
        verified_price_records=verified_records,
        freshness_status=summary_freshness,
        latest_recorded_date=latest_date,
        latest_prices=latest_prices,
        trend=trend,
        comparison=comparison,
        available_crops=crops_list,
        available_districts=districts_list,
    )


def _upsert_mandi_price_record(
    db: Session,
    *,
    mandi: Mandi,
    crop_name: str,
    category: str,
    variety: str,
    min_price: Decimal,
    modal_price: Decimal,
    max_price: Decimal,
    unit: str,
    arrival_quantity_tonnes: Decimal | None,
    recorded_date: date,
    source: str,
    source_reference: str | None,
    fetched_at: datetime | None,
    created_by_id: UUID | None,
    is_demo: bool,
) -> str:
    """
    Idempotently insert/update a mandi price record while protecting newer entries
    from being overwritten by older data. Returns 'inserted' | 'updated' | 'skipped_duplicate' | 'skipped_older'.
    """
    existing_exact = db.scalar(
        select(MandiPrice).where(
            MandiPrice.mandi_id == mandi.id,
            MandiPrice.crop_name == crop_name,
            MandiPrice.variety == variety,
            MandiPrice.recorded_date == recorded_date,
        )
    )
    if existing_exact is not None:
        if (
            existing_exact.min_price == min_price
            and existing_exact.modal_price == modal_price
            and existing_exact.max_price == max_price
            and existing_exact.is_demo == is_demo
            and existing_exact.source == source
        ):
            return "skipped_duplicate"
        # Protect verified non-demo data from accidental demo downgrade
        if not existing_exact.is_demo and is_demo:
            return "skipped_duplicate"
        existing_exact.category = category
        existing_exact.min_price = min_price
        existing_exact.modal_price = modal_price
        existing_exact.max_price = max_price
        existing_exact.unit = unit
        existing_exact.arrival_quantity_tonnes = arrival_quantity_tonnes
        existing_exact.source = source
        existing_exact.source_reference = source_reference
        existing_exact.fetched_at = fetched_at
        existing_exact.created_by_id = created_by_id
        existing_exact.is_demo = is_demo
        db.add(existing_exact)
        db.flush()
        return "updated"

    latest_date = db.scalar(
        select(func.max(MandiPrice.recorded_date)).where(
            MandiPrice.mandi_id == mandi.id,
            func.lower(MandiPrice.crop_name) == crop_name.lower(),
            func.lower(MandiPrice.variety) == variety.lower(),
            MandiPrice.is_demo.is_(False),
        )
    )
    if not is_demo and latest_date is not None and recorded_date < latest_date:
        return "skipped_older"

    row = MandiPrice(
        mandi_id=mandi.id,
        crop_name=crop_name,
        category=category,
        variety=variety,
        min_price=min_price,
        modal_price=modal_price,
        max_price=max_price,
        unit=unit,
        arrival_quantity_tonnes=arrival_quantity_tonnes,
        recorded_date=recorded_date,
        source=source,
        source_reference=source_reference,
        fetched_at=fetched_at,
        created_by_id=created_by_id,
        is_demo=is_demo,
    )
    db.add(row)
    db.flush()
    return "inserted"


def create_manual_mandi_price(
    db: Session,
    *,
    admin: User,
    payload: MandiPriceCreateRequest,
) -> MandiPriceResponse:
    mandi = db.get(Mandi, payload.mandi_id)
    if mandi is None:
        raise AppException(
            detail="Mandi not found.",
            code="MANDI_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    crop_name = _normalize_title(payload.crop_name)
    category = _normalize_title(payload.category)
    variety = _normalize_text(payload.variety) or "Standard"
    is_demo = not payload.confirmed_verified
    now = utc_now()
    _acquire_mandi_write_lock(db)

    outcome = _upsert_mandi_price_record(
        db,
        mandi=mandi,
        crop_name=crop_name,
        category=category,
        variety=variety,
        min_price=payload.min_price.quantize(Decimal("0.01")),
        modal_price=payload.modal_price.quantize(Decimal("0.01")),
        max_price=payload.max_price.quantize(Decimal("0.01")),
        unit=payload.unit,
        arrival_quantity_tonnes=payload.arrival_quantity_tonnes,
        recorded_date=payload.recorded_date,
        source="admin_entry",
        source_reference=_normalize_text(payload.source_reference) or "admin_manual",
        fetched_at=now,
        created_by_id=admin.id,
        is_demo=is_demo,
    )
    if outcome == "skipped_older":
        raise AppException(
            detail="A newer verified record already exists for this mandi, crop, and variety.",
            code="OLDER_PRICE_RECORD_REJECTED",
            status_code=status.HTTP_409_CONFLICT,
        )

    db.flush()
    saved = db.scalar(
        select(MandiPrice).where(
            MandiPrice.mandi_id == mandi.id,
            MandiPrice.crop_name == crop_name,
            MandiPrice.variety == variety,
            MandiPrice.recorded_date == payload.recorded_date,
        )
    )
    assert saved is not None
    audit_service.record_admin_audit(
        db,
        admin_id=admin.id,
        action="mandi_price_manual_upsert",
        target_type="mandi_price",
        target_id=saved.id,
        details={
            "outcome": outcome,
            "mandi_id": str(mandi.id),
            "crop_name": crop_name,
            "recorded_date": payload.recorded_date.isoformat(),
            "is_demo": is_demo,
        },
    )
    db.commit()
    db.refresh(saved)
    return _to_price_response(saved, mandi)


def import_mandi_prices_csv(
    db: Session,
    *,
    admin: User,
    raw_bytes: bytes,
    dry_run: bool = True,
    confirmed_verified: bool = False,
) -> CSVImportSummaryResponse:
    if not raw_bytes:
        raise AppException(
            detail="Uploaded CSV file is empty.",
            code="EMPTY_CSV_FILE",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    if len(raw_bytes) > settings.MAX_CSV_UPLOAD_BYTES:
        raise AppException(
            detail=f"CSV file exceeds maximum allowed size ({settings.MAX_CSV_UPLOAD_BYTES} bytes).",
            code="PAYLOAD_TOO_LARGE",
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
        )

    try:
        text_content = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppException(
            detail="CSV file must be UTF-8 encoded.",
            code="INVALID_CSV_ENCODING",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        ) from exc

    reader = csv.DictReader(io.StringIO(text_content))
    if not reader.fieldnames:
        raise AppException(
            detail="CSV file must contain a header row.",
            code="MISSING_CSV_HEADERS",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    normalized_headers = {h.strip().lower() for h in reader.fieldnames if h}
    missing_headers = sorted(REQUIRED_CSV_HEADERS - normalized_headers)
    if missing_headers:
        raise AppException(
            detail=f"Missing required CSV headers: {', '.join(missing_headers)}.",
            code="INVALID_CSV_HEADERS",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    parsed_rows: list[dict[str, Any]] = []
    reports: list[CSVImportRowReport] = []
    seen_keys: set[tuple[str, str, str, str, str, date]] = set()
    today = date.today()

    for idx, raw_row in enumerate(reader, start=2):
        row = {str(k).strip().lower(): _normalize_text(v) for k, v in raw_row.items() if k}
        mandi_name = row.get("mandi_name", "")
        state = _normalize_title(row.get("state"))
        district = _normalize_title(row.get("district"))
        crop_name = _normalize_title(row.get("crop_name"))
        category = _normalize_title(row.get("category"))
        variety = row.get("variety") or "Standard"
        unit = (row.get("unit") or "quintal").lower()
        market_code = row.get("market_code") or None
        source_ref = row.get("source_reference") or "admin_csv_upload"
        rec_date_raw = row.get("recorded_date", "")

        def _err(msg: str) -> None:
            reports.append(
                CSVImportRowReport(
                    row_number=idx,
                    status="error",
                    mandi_name=mandi_name or None,
                    crop_name=crop_name or None,
                    recorded_date=rec_date_raw or None,
                    message=msg,
                )
            )

        if not mandi_name or not state or not district or not crop_name or not category:
            _err("mandi_name, state, district, crop_name, and category are required.")
            continue

        if unit not in ("kg", "quintal", "ton"):
            _err(f"Unsupported unit '{unit}'. Allowed values: kg, quintal, ton.")
            continue

        parsed_date = _parse_date_flexible(rec_date_raw)
        if parsed_date is None:
            _err(f"Invalid recorded_date '{rec_date_raw}'. Use YYYY-MM-DD or DD/MM/YYYY.")
            continue
        if parsed_date > today:
            _err("recorded_date cannot be in the future.")
            continue

        try:
            min_p = Decimal(row.get("min_price", "")).quantize(Decimal("0.01"))
            modal_p = Decimal(row.get("modal_price", "")).quantize(Decimal("0.01"))
            max_p = Decimal(row.get("max_price", "")).quantize(Decimal("0.01"))
        except (InvalidOperation, ValueError):
            _err("min_price, modal_price, and max_price must be valid numbers.")
            continue

        if min_p < 0 or not (min_p <= modal_p <= max_p):
            _err("Prices must satisfy 0 <= min_price <= modal_price <= max_price.")
            continue

        arr_tonnes: Decimal | None = None
        raw_arr = row.get("arrival_quantity_tonnes", "")
        if raw_arr:
            try:
                arr_tonnes = Decimal(raw_arr).quantize(Decimal("0.01"))
                if arr_tonnes < 0:
                    _err("arrival_quantity_tonnes cannot be negative.")
                    continue
            except (InvalidOperation, ValueError):
                _err("arrival_quantity_tonnes must be numeric when provided.")
                continue

        dedup_key = (
            mandi_name.lower(),
            state.lower(),
            district.lower(),
            crop_name.lower(),
            variety.lower(),
            parsed_date,
        )
        if dedup_key in seen_keys:
            reports.append(
                CSVImportRowReport(
                    row_number=idx,
                    status="skipped_duplicate",
                    mandi_name=mandi_name,
                    crop_name=crop_name,
                    recorded_date=parsed_date.isoformat(),
                    message="Duplicate row within the uploaded CSV file.",
                )
            )
            continue
        seen_keys.add(dedup_key)

        parsed_rows.append(
            {
                "row_number": idx,
                "mandi_name": mandi_name,
                "market_code": market_code,
                "state": state,
                "district": district,
                "crop_name": crop_name,
                "category": category,
                "variety": variety,
                "min_price": min_p,
                "modal_price": modal_p,
                "max_price": max_p,
                "unit": unit,
                "arrival_quantity_tonnes": arr_tonnes,
                "recorded_date": parsed_date,
                "source_reference": source_ref,
            }
        )

    is_demo = not confirmed_verified
    error_count = sum(1 for r in reports if r.status == "error")
    skipped_dup_count = sum(1 for r in reports if r.status == "skipped_duplicate")
    inserted_count = 0
    updated_count = 0
    skipped_older_count = 0
    valid_rows = len(parsed_rows)
    total_rows = valid_rows + error_count + skipped_dup_count

    if dry_run or error_count > 0:
        for item in parsed_rows:
            reports.append(
                CSVImportRowReport(
                    row_number=item["row_number"],
                    status="valid",
                    mandi_name=item["mandi_name"],
                    crop_name=item["crop_name"],
                    recorded_date=item["recorded_date"].isoformat(),
                    message=(
                        "Validated cleanly (dry run)."
                        if dry_run
                        else "Not committed because other CSV rows contain validation errors."
                    ),
                )
            )
        reports.sort(key=lambda r: r.row_number)
        return CSVImportSummaryResponse(
            dry_run=dry_run,
            confirmed_verified=confirmed_verified,
            source="admin_csv_import",
            total_rows=total_rows,
            valid_rows=valid_rows,
            inserted_count=0,
            updated_count=0,
            skipped_duplicate_count=skipped_dup_count,
            skipped_older_count=0,
            error_count=error_count,
            rows=reports,
        )

    now = utc_now()
    try:
        _acquire_mandi_write_lock(db)
        for item in parsed_rows:
            mandi = _get_or_create_mandi(
                db,
                name=item["mandi_name"],
                state=item["state"],
                district=item["district"],
                market_code=item["market_code"],
            )
            outcome = _upsert_mandi_price_record(
                db,
                mandi=mandi,
                crop_name=item["crop_name"],
                category=item["category"],
                variety=item["variety"],
                min_price=item["min_price"],
                modal_price=item["modal_price"],
                max_price=item["max_price"],
                unit=item["unit"],
                arrival_quantity_tonnes=item["arrival_quantity_tonnes"],
                recorded_date=item["recorded_date"],
                source="admin_csv_import",
                source_reference=item["source_reference"],
                fetched_at=now,
                created_by_id=admin.id,
                is_demo=is_demo,
            )
            if outcome == "inserted":
                inserted_count += 1
            elif outcome == "updated":
                updated_count += 1
            elif outcome == "skipped_duplicate":
                skipped_dup_count += 1
            elif outcome == "skipped_older":
                skipped_older_count += 1

            reports.append(
                CSVImportRowReport(
                    row_number=item["row_number"],
                    status=outcome,  # type: ignore[arg-type]
                    mandi_name=item["mandi_name"],
                    crop_name=item["crop_name"],
                    recorded_date=item["recorded_date"].isoformat(),
                    message=f"Row processed with outcome: {outcome}.",
                )
            )

        audit_service.record_admin_audit(
            db,
            admin_id=admin.id,
            action="mandi_price_csv_import",
            target_type="mandi_price",
            target_id=admin.id,
            details={
                "total_rows": total_rows,
                "inserted_count": inserted_count,
                "updated_count": updated_count,
                "skipped_duplicate_count": skipped_dup_count,
                "skipped_older_count": skipped_older_count,
                "confirmed_verified": confirmed_verified,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    reports.sort(key=lambda r: r.row_number)
    return CSVImportSummaryResponse(
        dry_run=False,
        confirmed_verified=confirmed_verified,
        source="admin_csv_import",
        total_rows=total_rows,
        valid_rows=valid_rows,
        inserted_count=inserted_count,
        updated_count=updated_count,
        skipped_duplicate_count=skipped_dup_count,
        skipped_older_count=skipped_older_count,
        error_count=0,
        rows=reports,
    )


def _fetch_data_gov_page(
    client: httpx.Client,
    url: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    retries = settings.DATA_GOV_MAX_RETRIES
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            resp = client.get(url, params=params)
            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt < retries:
                    time.sleep(min(2.0, 0.4 * (attempt + 1)))
                    continue
                raise AppException(
                    detail=f"Government mandi API returned HTTP {resp.status_code}.",
                    code="DATA_GOV_UPSTREAM_ERROR",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )
            if resp.status_code in (401, 403):
                raise AppException(
                    detail="Government mandi API rejected configured DATA_GOV_API_KEY.",
                    code="DATA_GOV_AUTH_FAILED",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )
            if resp.status_code >= 400:
                raise AppException(
                    detail=f"Government mandi API request failed (HTTP {resp.status_code}).",
                    code="DATA_GOV_UPSTREAM_ERROR",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )
            payload = resp.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
                raise AppException(
                    detail="Government mandi API returned an unexpected payload structure.",
                    code="DATA_GOV_MALFORMED_RESPONSE",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )
            return payload
        except AppException:
            raise
        except httpx.TimeoutException as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(0.3 * (attempt + 1))
                continue
            raise AppException(
                detail="Timed out connecting to Government mandi API (api.data.gov.in).",
                code="DATA_GOV_TIMEOUT",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(0.3 * (attempt + 1))
                continue
            raise AppException(
                detail="Unable to reach Government mandi API cleanly.",
                code="DATA_GOV_UPSTREAM_ERROR",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc

    raise AppException(
        detail=f"Government mandi API failed: {type(last_exc).__name__ if last_exc else 'Unknown'}",
        code="DATA_GOV_UPSTREAM_ERROR",
        status_code=status.HTTP_502_BAD_GATEWAY,
    )


def sync_data_gov_mandi_prices(
    db: Session,
    *,
    admin: User,
    payload: DataGovSyncRequest,
) -> DataGovSyncResponse:
    """
    Synchronize verified daily wholesale mandi prices from data.gov.in (Agmarknet).
    Fails closed with HTTP 503 if DATA_GOV_API_KEY is missing. Never logs API keys.
    """
    if not settings.is_data_gov_configured:
        raise AppException(
            detail="DATA_GOV_API_KEY is not configured on the server.",
            code="DATA_GOV_NOT_CONFIGURED",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    resource_id = settings.DATA_GOV_MANDI_RESOURCE_ID.strip()
    base_url = settings.DATA_GOV_API_BASE_URL.rstrip("/")
    url = f"{base_url}/{resource_id}"
    now = utc_now()
    today = date.today()

    pages_fetched = 0
    records_received = 0
    inserted_count = 0
    updated_count = 0
    skipped_duplicate_count = 0
    skipped_older_count = 0
    skipped_invalid_count = 0

    try:
        with httpx.Client(timeout=settings.DATA_GOV_HTTP_TIMEOUT_SECONDS) as client:
            for page_idx in range(payload.max_pages):
                params: dict[str, Any] = {
                    "api-key": settings.DATA_GOV_API_KEY.strip(),
                    "format": "json",
                    "limit": payload.page_limit,
                    "offset": page_idx * payload.page_limit,
                }
                if payload.state and payload.state.strip():
                    params["filters[state]"] = payload.state.strip()
                if payload.district and payload.district.strip():
                    params["filters[district]"] = payload.district.strip()
                if payload.commodity and payload.commodity.strip():
                    params["filters[commodity]"] = payload.commodity.strip()

                data = _fetch_data_gov_page(client, url, params)
                pages_fetched += 1
                batch = data.get("records", [])
                records_received += len(batch)

                for rec in batch:
                    if not isinstance(rec, dict):
                        skipped_invalid_count += 1
                        continue
                    state = _normalize_title(str(rec.get("state", "")))
                    district = _normalize_title(str(rec.get("district", "")))
                    market = _normalize_text(str(rec.get("market", "")))
                    commodity = _normalize_title(str(rec.get("commodity", "")))
                    variety = _normalize_text(str(rec.get("variety", ""))) or "Standard"
                    arrival_date = _parse_date_flexible(str(rec.get("arrival_date", "")))

                    if not state or not district or not market or not commodity or arrival_date is None:
                        skipped_invalid_count += 1
                        continue
                    if arrival_date > today:
                        skipped_invalid_count += 1
                        continue

                    try:
                        min_p = Decimal(str(rec.get("min_price", ""))).quantize(Decimal("0.01"))
                        modal_p = Decimal(str(rec.get("modal_price", ""))).quantize(Decimal("0.01"))
                        max_p = Decimal(str(rec.get("max_price", ""))).quantize(Decimal("0.01"))
                    except (InvalidOperation, ValueError):
                        skipped_invalid_count += 1
                        continue

                    if min_p < 0 or not (min_p <= modal_p <= max_p):
                        skipped_invalid_count += 1
                        continue

                    _acquire_mandi_write_lock(db)
                    mandi = _get_or_create_mandi(
                        db,
                        name=market,
                        state=state,
                        district=district,
                    )
                    outcome = _upsert_mandi_price_record(
                        db,
                        mandi=mandi,
                        crop_name=commodity,
                        category=_infer_category(commodity),
                        variety=variety,
                        min_price=min_p,
                        modal_price=modal_p,
                        max_price=max_p,
                        unit="quintal",
                        arrival_quantity_tonnes=None,
                        recorded_date=arrival_date,
                        source="data_gov_agmarknet",
                        source_reference=f"resource:{resource_id}",
                        fetched_at=now,
                        created_by_id=admin.id,
                        is_demo=False,
                    )
                    if outcome == "inserted":
                        inserted_count += 1
                    elif outcome == "updated":
                        updated_count += 1
                    elif outcome == "skipped_duplicate":
                        skipped_duplicate_count += 1
                    elif outcome == "skipped_older":
                        skipped_older_count += 1

                if len(batch) < payload.page_limit:
                    break

        audit_service.record_admin_audit(
            db,
            admin_id=admin.id,
            action="mandi_price_data_gov_sync",
            target_type="mandi_price",
            target_id=admin.id,
            details={
                "dataset_id": resource_id,
                "pages_fetched": pages_fetched,
                "records_received": records_received,
                "inserted_count": inserted_count,
                "updated_count": updated_count,
                "skipped_duplicate_count": skipped_duplicate_count,
                "skipped_older_count": skipped_older_count,
                "skipped_invalid_count": skipped_invalid_count,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    logger.info(
        "data.gov.in sync complete (dataset=%s, pages=%s, received=%s, inserted=%s, updated=%s)",
        resource_id,
        pages_fetched,
        records_received,
        inserted_count,
        updated_count,
    )
    return DataGovSyncResponse(
        dataset_id=resource_id,
        source="data_gov_agmarknet",
        fetched_at=now,
        pages_fetched=pages_fetched,
        records_received=records_received,
        inserted_count=inserted_count,
        updated_count=updated_count,
        skipped_duplicate_count=skipped_duplicate_count,
        skipped_older_count=skipped_older_count,
        skipped_invalid_count=skipped_invalid_count,
    )


def list_my_price_alerts(db: Session, user: User) -> PriceAlertListResponse:
    alerts = db.scalars(
        select(PriceAlert)
        .options(joinedload(PriceAlert.mandi))
        .where(PriceAlert.user_id == user.id)
        .order_by(PriceAlert.is_active.desc(), PriceAlert.created_at.desc())
    ).all()
    return PriceAlertListResponse(
        items=[_to_alert_response(a) for a in alerts],
        auto_trigger_active=False,
        trigger_status_note=AUTO_ALERT_STATUS_NOTE,
    )


def create_price_alert(
    db: Session, user: User, payload: PriceAlertCreateRequest
) -> PriceAlertResponse:
    if payload.mandi_id is not None:
        mandi = db.get(Mandi, payload.mandi_id)
        if mandi is None:
            raise AppException(
                detail="Selected mandi was not found.",
                code="MANDI_NOT_FOUND",
                status_code=status.HTTP_404_NOT_FOUND,
            )

    alert = PriceAlert(
        user_id=user.id,
        mandi_id=payload.mandi_id,
        crop_name=_normalize_title(payload.crop_name),
        variety=_normalize_text(payload.variety) or None,
        state=_normalize_title(payload.state) or None,
        district=_normalize_title(payload.district) or None,
        target_price=payload.target_price.quantize(Decimal("0.01")),
        condition=payload.condition,
        note=_normalize_text(payload.note) or None,
        is_active=True,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    loaded = db.scalar(
        select(PriceAlert).options(joinedload(PriceAlert.mandi)).where(PriceAlert.id == alert.id)
    )
    return _to_alert_response(loaded or alert)


def _get_owned_alert_or_raise(db: Session, alert_id: UUID, user: User) -> PriceAlert:
    alert = db.scalar(
        select(PriceAlert).options(joinedload(PriceAlert.mandi)).where(PriceAlert.id == alert_id)
    )
    if alert is None:
        raise AppException(
            detail="Price alert not found.",
            code="PRICE_ALERT_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if alert.user_id != user.id:
        raise AppException(
            detail="You do not have permission to access this price alert.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return alert


def update_price_alert(
    db: Session, alert_id: UUID, user: User, payload: PriceAlertUpdateRequest
) -> PriceAlertResponse:
    alert = _get_owned_alert_or_raise(db, alert_id, user)
    if payload.mandi_id is not None:
        mandi = db.get(Mandi, payload.mandi_id)
        if mandi is None:
            raise AppException(
                detail="Selected mandi was not found.",
                code="MANDI_NOT_FOUND",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        alert.mandi_id = payload.mandi_id
    if payload.crop_name is not None:
        alert.crop_name = _normalize_title(payload.crop_name)
    if payload.variety is not None:
        alert.variety = _normalize_text(payload.variety) or None
    if payload.state is not None:
        alert.state = _normalize_title(payload.state) or None
    if payload.district is not None:
        alert.district = _normalize_title(payload.district) or None
    if payload.target_price is not None:
        alert.target_price = payload.target_price.quantize(Decimal("0.01"))
    if payload.condition is not None:
        alert.condition = payload.condition
    if payload.note is not None:
        alert.note = _normalize_text(payload.note) or None
    if payload.is_active is not None:
        alert.is_active = payload.is_active

    db.add(alert)
    db.commit()
    db.refresh(alert)
    reloaded = _get_owned_alert_or_raise(db, alert.id, user)
    return _to_alert_response(reloaded)


def delete_price_alert(db: Session, alert_id: UUID, user: User) -> None:
    alert = _get_owned_alert_or_raise(db, alert_id, user)
    db.delete(alert)
    db.commit()
