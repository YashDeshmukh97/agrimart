from datetime import date, timedelta
import json
from typing import Any
from uuid import UUID

from fastapi import status
from google import genai
from google.genai import types
from google.genai._interactions import APITimeoutError as GenAIInteractionsTimeoutError
from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AppException
from app.core.logging import logger
from app.models.bid import Bid
from app.models.chat import ChatMessage, ChatSession
from app.models.crop import CropListing
from app.models.mandi import Mandi, MandiPrice
from app.models.order import Order
from app.models.pool import GroupPool
from app.models.user import BuyerProfile, User
from app.schemas.chat import (
    AIChatRequest,
    AIChatResponse,
    AIConfirmCropResponse,
    AISessionCreateRequest,
    ChatMessageResponse,
    ChatSessionDetailResponse,
    ChatSessionListResponse,
    ChatSessionSummaryResponse,
    LanguageCode,
    PrepareCropListingDraftArgs,
    QueryBuyerDemandArgs,
    QueryGroupPoolsArgs,
    QueryMandiPricesArgs,
    QueryMarketplaceListingsArgs,
    QueryMyAccountSummaryArgs,
    QueryMyCropsArgs,
    ResponseMode,
)
from app.services.ai_fallback_service import (
    classify_supported_intent,
    execute_deterministic_intent,
)
from app.schemas.crop import CropCreateRequest
from app.services.crop_service import create_crop_listing

_LANGUAGE_NAMES: dict[LanguageCode, str] = {
    "en": "English",
    "hi": "Hindi (Devanagari, or natural Hinglish if the user wrote in Hinglish)",
    "mr": "Marathi (Devanagari)",
}

_GEMINI_TOOL_DECLARATIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": "query_my_crops",
        "description": "Retrieve the authenticated farmer's own crop listings from PostgreSQL.",
        "parameters": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "description": "Optional status filter (draft, active, in_pool, reserved, sold, expired, archived).",
                },
                "category": {"type": "string", "description": "Optional crop category filter."},
                "search": {"type": "string", "description": "Optional keyword matching crop name or variety."},
                "limit": {"type": "integer", "description": "Maximum records (1 to 20)."},
            },
        },
    },
    {
        "type": "function",
        "name": "query_marketplace_listings",
        "description": "Search active, moderated marketplace crop listings in PostgreSQL.",
        "parameters": {
            "type": "object",
            "properties": {
                "crop_name": {"type": "string"},
                "category": {"type": "string"},
                "state": {"type": "string"},
                "district": {"type": "string"},
                "max_price": {"type": "number"},
                "limit": {"type": "integer", "description": "Maximum records (1 to 20)."},
            },
        },
    },
    {
        "type": "function",
        "name": "query_mandi_prices",
        "description": "Query stored mandi price records from PostgreSQL mandis and mandi_prices tables.",
        "parameters": {
            "type": "object",
            "properties": {
                "crop_name": {"type": "string"},
                "category": {"type": "string"},
                "state": {"type": "string"},
                "district": {"type": "string"},
                "days": {"type": "integer", "description": "Lookback window in days (1 to 365)."},
                "limit": {"type": "integer", "description": "Maximum records (1 to 20)."},
            },
        },
    },
    {
        "type": "function",
        "name": "query_buyer_demand",
        "description": "Query aggregated active buyer preferences and open bid demand in PostgreSQL without PII.",
        "parameters": {
            "type": "object",
            "properties": {
                "crop_name": {"type": "string"},
                "category": {"type": "string"},
                "district": {"type": "string"},
                "limit": {"type": "integer", "description": "Maximum records (1 to 20)."},
            },
        },
    },
    {
        "type": "function",
        "name": "query_group_pools",
        "description": "Query collective farmer group selling pools in PostgreSQL.",
        "parameters": {
            "type": "object",
            "properties": {
                "crop_name": {"type": "string"},
                "state": {"type": "string"},
                "district": {"type": "string"},
                "status": {"type": "string"},
                "limit": {"type": "integer", "description": "Maximum records (1 to 20)."},
            },
        },
    },
    {
        "type": "function",
        "name": "query_my_account_summary",
        "description": "Retrieve the authenticated user's own non-sensitive profile summary and activity counts.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "prepare_crop_listing_draft",
        "description": (
            "Validate a farmer's proposed crop listing details against Agrimart's CropCreateRequest schema. "
            "Does NOT write to PostgreSQL; returns missing/invalid fields or a validated summary for user confirmation."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "crop_name": {"type": "string", "description": "Crop name, e.g. Onion, Wheat, Soybean."},
                "category": {
                    "type": "string",
                    "description": "Category such as Vegetables, Grains, Pulses, Fruits, Oilseeds, Spices, Cash Crops.",
                },
                "variety": {"type": "string"},
                "quantity": {"type": "number", "description": "Positive numeric quantity."},
                "unit": {"type": "string", "enum": ["kg", "quintal", "ton"]},
                "min_price_per_unit": {"type": "number", "description": "Positive INR price per unit."},
                "quality_grade": {"type": "string", "enum": ["A", "B", "C", "organic"]},
                "harvest_date": {"type": "string", "description": "YYYY-MM-DD harvest date."},
                "available_until": {"type": "string", "description": "Optional YYYY-MM-DD expiry date >= harvest_date."},
                "description": {"type": "string"},
                "state": {"type": "string"},
                "district": {"type": "string"},
                "status": {"type": "string", "enum": ["active", "draft"]},
            },
        },
    },
]


def create_genai_client() -> genai.Client:
    """Instantiate the official Google GenAI SDK client with bounded single-attempt retries."""
    return genai.Client(
        api_key=settings.GEMINI_API_KEY.strip(),
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )


def _build_system_instruction(user: User, language: LanguageCode) -> str:
    today_iso = date.today().isoformat()
    lang_desc = _LANGUAGE_NAMES.get(language, "English")
    return (
        "You are Kisan Sahayak, the multilingual AI agricultural marketplace assistant for Agrimart.\n"
        f"Authenticated user role: {user.role}. Account default location: {user.district}, {user.state}.\n"
        f"Current server date: {today_iso}.\n"
        f"Preferred response language setting: {lang_desc}. If the user writes in another supported language "
        "(English, Hindi, Marathi, or Hinglish), respond clearly in the user's selected/message language.\n\n"
        "STRICT GROUNDING & SAFETY RULES:\n"
        "1. NEVER fabricate mandi prices, marketplace supply, buyer counts, bids, group pools, or account data.\n"
        "2. Before answering any question about mandi prices, listings, buyer demand, pools, or user account items, "
        "you MUST invoke the matching PostgreSQL tool first.\n"
        "3. If a tool returns available=false or count=0, state honestly that no verified matching records exist in "
        "Agrimart's database right now.\n"
        "4. If any tool output has contains_demo_data=true, explicitly mention that demonstration (DEMO DATA) records were included.\n"
        "5. Never ask for or expose private PII (phone numbers, emails, UPI IDs, bank details) or internal SQL.\n"
        "6. When a farmer wants to list a crop (e.g., 'crop list karna hai' / 'add crop'):\n"
        "   - Collect missing required details conversationally: crop_name, category, quantity, unit (kg/quintal/ton), "
        "min_price_per_unit (INR), quality_grade (A/B/C/organic), harvest_date (YYYY-MM-DD), state, and district.\n"
        "   - Once enough fields are gathered (or to check what is missing), call prepare_crop_listing_draft.\n"
        "   - Present a clear summary and tell the farmer to click the 'Confirm & Publish Crop' button shown on the confirmation card. "
        "NEVER claim the crop has already been created or saved before the confirmation endpoint executes."
    )


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _exec_query_my_crops(
    db: Session, user: User, raw_args: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any], None]:
    if user.role != "farmer":
        result = {
            "available": False,
            "count": 0,
            "records": [],
            "contains_demo_data": False,
            "note": f"Only farmer accounts hold crop listings (current role: '{user.role}').",
        }
        return result, {
            "tool": "query_my_crops",
            "source_table": "crop_listings",
            "record_count": 0,
            "available": False,
            "contains_demo_data": False,
        }, None

    args = QueryMyCropsArgs.model_validate(raw_args)
    conditions = [CropListing.farmer_id == user.id]
    if args.status:
        conditions.append(CropListing.status == args.status.strip())
    if args.category:
        conditions.append(CropListing.category.ilike(f"%{_escape_like(args.category.strip())}%"))
    if args.search:
        term = f"%{_escape_like(args.search.strip())}%"
        conditions.append(CropListing.crop_name.ilike(term) | CropListing.variety.ilike(term))

    rows = db.scalars(
        select(CropListing)
        .where(*conditions)
        .order_by(CropListing.created_at.desc())
        .limit(args.limit)
    ).all()

    records = [
        {
            "id": str(row.id),
            "crop_name": row.crop_name,
            "category": row.category,
            "variety": row.variety,
            "quantity": float(row.quantity),
            "unit": row.unit,
            "min_price_per_unit": float(row.min_price_per_unit),
            "quality_grade": row.quality_grade,
            "status": row.status,
            "harvest_date": row.harvest_date.isoformat(),
            "state": row.state,
            "district": row.district,
            "is_demo": row.is_demo,
        }
        for row in rows
    ]
    has_demo = any(bool(row.is_demo) for row in rows)
    result = {
        "available": len(records) > 0,
        "count": len(records),
        "records": records,
        "contains_demo_data": has_demo,
        "note": "No crop listings found for your account matching these filters." if not records else "Grounded from farmer's PostgreSQL crop_listings.",
    }
    source = {
        "tool": "query_my_crops",
        "source_table": "crop_listings",
        "record_count": len(records),
        "available": len(records) > 0,
        "contains_demo_data": has_demo,
    }
    return result, source, None


def _exec_query_marketplace_listings(
    db: Session, _user: User, raw_args: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any], None]:
    args = QueryMarketplaceListingsArgs.model_validate(raw_args)
    conditions = [
        User.is_active.is_(True),
        CropListing.status.in_(("active", "in_pool")),
        CropListing.quantity > 0,
        CropListing.moderation_status == "clear",
    ]
    if args.crop_name:
        term = f"%{_escape_like(args.crop_name.strip())}%"
        conditions.append(CropListing.crop_name.ilike(term) | CropListing.variety.ilike(term))
    if args.category:
        conditions.append(CropListing.category.ilike(f"%{_escape_like(args.category.strip())}%"))
    if args.state:
        conditions.append(CropListing.state.ilike(f"%{_escape_like(args.state.strip())}%"))
    if args.district:
        conditions.append(CropListing.district.ilike(f"%{_escape_like(args.district.strip())}%"))
    if args.max_price is not None:
        conditions.append(CropListing.min_price_per_unit <= args.max_price)

    rows = db.execute(
        select(CropListing, User.verification_status)
        .join(User, CropListing.farmer_id == User.id)
        .where(*conditions)
        .order_by(CropListing.created_at.desc())
        .limit(args.limit)
    ).all()

    records = [
        {
            "id": str(crop.id),
            "crop_name": crop.crop_name,
            "category": crop.category,
            "variety": crop.variety,
            "quantity": float(crop.quantity),
            "unit": crop.unit,
            "min_price_per_unit": float(crop.min_price_per_unit),
            "quality_grade": crop.quality_grade,
            "state": crop.state,
            "district": crop.district,
            "seller_verification_status": ver_status,
            "is_demo": crop.is_demo,
        }
        for crop, ver_status in rows
    ]
    has_demo = any(bool(crop.is_demo) for crop, _ in rows)
    result = {
        "available": len(records) > 0,
        "count": len(records),
        "records": records,
        "contains_demo_data": has_demo,
        "note": "No active marketplace listings matched this search." if not records else "Public active marketplace listings without private seller contact PII.",
    }
    source = {
        "tool": "query_marketplace_listings",
        "source_table": "crop_listings",
        "record_count": len(records),
        "available": len(records) > 0,
        "contains_demo_data": has_demo,
    }
    return result, source, None


def _exec_query_mandi_prices(
    db: Session, _user: User, raw_args: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any], None]:
    args = QueryMandiPricesArgs.model_validate(raw_args)
    cutoff = date.today() - timedelta(days=args.days)
    conditions = [Mandi.is_active.is_(True), MandiPrice.recorded_date >= cutoff]
    if args.crop_name:
        conditions.append(MandiPrice.crop_name.ilike(f"%{_escape_like(args.crop_name.strip())}%"))
    if args.category:
        conditions.append(MandiPrice.category.ilike(f"%{_escape_like(args.category.strip())}%"))
    if args.state:
        conditions.append(Mandi.state.ilike(f"%{_escape_like(args.state.strip())}%"))
    if args.district:
        conditions.append(Mandi.district.ilike(f"%{_escape_like(args.district.strip())}%"))

    rows = db.execute(
        select(MandiPrice, Mandi)
        .join(Mandi, MandiPrice.mandi_id == Mandi.id)
        .where(*conditions)
        .order_by(MandiPrice.recorded_date.desc())
        .limit(args.limit)
    ).all()

    records = [
        {
            "mandi_name": mandi.name,
            "state": mandi.state,
            "district": mandi.district,
            "crop_name": price.crop_name,
            "category": price.category,
            "variety": price.variety,
            "min_price": float(price.min_price),
            "modal_price": float(price.modal_price),
            "max_price": float(price.max_price),
            "unit": price.unit,
            "recorded_date": price.recorded_date.isoformat(),
            "source": price.source,
            "is_demo": price.is_demo,
        }
        for price, mandi in rows
    ]
    has_demo = any(bool(price.is_demo) for price, _ in rows)
    result = {
        "available": len(records) > 0,
        "count": len(records),
        "records": records,
        "contains_demo_data": has_demo,
        "note": (
            "No verified mandi price records exist in Agrimart PostgreSQL for this filter yet. Do not invent prices."
            if not records
            else "Retrieved from PostgreSQL mandi_prices & mandis."
        ),
    }
    source = {
        "tool": "query_mandi_prices",
        "source_table": "mandi_prices",
        "record_count": len(records),
        "available": len(records) > 0,
        "contains_demo_data": has_demo,
    }
    return result, source, None


def _exec_query_buyer_demand(
    db: Session, user: User, raw_args: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any], None]:
    from app.services import demand_service

    args = QueryBuyerDemandArgs.model_validate(raw_args)
    insights = demand_service.get_buyer_demand_insights(
        db,
        user,
        crop_name=args.crop_name,
        category=args.category,
        district=args.district,
        period_days=90,
        page=1,
        page_size=args.limit,
    )

    open_bid_demand = [
        {
            "crop_name": row.crop_name,
            "category": row.category,
            "variety": row.variety,
            "unit": row.unit,
            "open_bid_count": row.open_bid_count,
            "avg_offered_price": float(row.avg_bid_price) if row.avg_bid_price is not None else None,
            "total_quantity_requested": float(row.open_bid_quantity),
            "confirmed_order_count": row.confirmed_order_count,
            "confirmed_order_quantity": float(row.confirmed_order_quantity),
        }
        for row in insights.crop_demands.items
    ]

    total_signals = (
        insights.overview.open_bid_count
        + insights.overview.confirmed_order_count
        + insights.overview.registered_buyers_count
    )
    result = {
        "available": total_signals > 0,
        "count": total_signals,
        "open_bid_demand": open_bid_demand,
        "active_registered_buyers": insights.overview.registered_buyers_count,
        "qualifying_transaction_buyers": insights.overview.qualifying_active_buyers,
        "buyer_region_summary": [
            {
                "region": f"{loc.district}, {loc.state}",
                "buyer_count": loc.registered_buyer_profiles or loc.distinct_active_buyers,
                "open_bid_count": loc.open_bid_count,
                "confirmed_order_count": loc.confirmed_order_count,
            }
            for loc in insights.location_distribution[: args.limit]
        ],
        "contains_demo_data": False,
        "note": (
            "No matching buyer profiles, open bids, or confirmed orders found in PostgreSQL."
            if total_signals == 0
            else "Aggregated anonymized buyer demand using SQL-level rules without exposing personal or business identities."
        ),
    }
    source = {
        "tool": "query_buyer_demand",
        "source_table": "bids_orders_and_buyer_profiles",
        "record_count": total_signals,
        "available": total_signals > 0,
        "contains_demo_data": False,
    }
    return result, source, None


def _exec_query_group_pools(
    db: Session, _user: User, raw_args: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any], None]:
    args = QueryGroupPoolsArgs.model_validate(raw_args)
    conditions = [
        GroupPool.moderation_status == "clear",
        GroupPool.status != "draft",
    ]
    if args.crop_name:
        conditions.append(GroupPool.crop_name.ilike(f"%{_escape_like(args.crop_name.strip())}%"))
    if args.state:
        conditions.append(GroupPool.state.ilike(f"%{_escape_like(args.state.strip())}%"))
    if args.district:
        conditions.append(GroupPool.district.ilike(f"%{_escape_like(args.district.strip())}%"))
    if args.status:
        conditions.append(GroupPool.status == args.status.strip())

    rows = db.scalars(
        select(GroupPool)
        .where(*conditions)
        .order_by(GroupPool.created_at.desc())
        .limit(args.limit)
    ).all()

    pools = [
        {
            "id": str(pool.id),
            "title": pool.title,
            "crop_name": pool.crop_name,
            "category": pool.category,
            "variety": pool.variety,
            "quality_grade": pool.quality_grade,
            "current_quantity": float(pool.current_quantity),
            "target_quantity": float(pool.target_quantity),
            "unit": pool.unit,
            "target_price_per_unit": float(pool.target_price_per_unit),
            "state": pool.state,
            "district": pool.district,
            "status": pool.status,
            "is_demo": pool.is_demo,
        }
        for pool in rows
    ]
    has_demo = any(bool(pool.is_demo) for pool in rows)
    result = {
        "available": len(pools) > 0,
        "count": len(pools),
        "pools": pools,
        "contains_demo_data": has_demo,
        "note": (
            "No group selling pools currently exist in PostgreSQL."
            if not pools
            else "Retrieved from PostgreSQL group_pools."
        ),
    }
    source = {
        "tool": "query_group_pools",
        "source_table": "group_pools",
        "record_count": len(pools),
        "available": len(pools) > 0,
        "contains_demo_data": has_demo,
    }
    return result, source, None


def _exec_query_my_account_summary(
    db: Session, user: User, raw_args: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any], None]:
    QueryMyAccountSummaryArgs.model_validate(raw_args)
    summary: dict[str, Any] = {
        "available": True,
        "count": 1,
        "full_name": user.full_name,
        "role": user.role,
        "verification_status": user.verification_status,
        "preferred_language": user.preferred_language,
        "state": user.state,
        "district": user.district,
        "contains_demo_data": False,
    }
    if user.role == "farmer":
        total_crops = int(
            db.scalar(select(func.count(CropListing.id)).where(CropListing.farmer_id == user.id)) or 0
        )
        active_crops = int(
            db.scalar(
                select(func.count(CropListing.id)).where(
                    CropListing.farmer_id == user.id, CropListing.status == "active"
                )
            )
            or 0
        )
        open_bids = int(
            db.scalar(
                select(func.count(Bid.id))
                .join(CropListing, Bid.listing_id == CropListing.id)
                .where(CropListing.farmer_id == user.id, Bid.status.in_(("pending", "countered")))
            )
            or 0
        )
        orders_count = int(
            db.scalar(select(func.count(Order.id)).where(Order.farmer_id == user.id)) or 0
        )
        summary.update(
            {
                "total_crop_listings": total_crops,
                "active_crop_listings": active_crops,
                "open_incoming_bids": open_bids,
                "orders_count": orders_count,
            }
        )
    elif user.role == "buyer":
        open_bids = int(
            db.scalar(
                select(func.count(Bid.id)).where(
                    Bid.buyer_id == user.id, Bid.status.in_(("pending", "countered"))
                )
            )
            or 0
        )
        orders_count = int(
            db.scalar(select(func.count(Order.id)).where(Order.buyer_id == user.id)) or 0
        )
        summary.update({"open_bids_placed": open_bids, "orders_count": orders_count})

    source = {
        "tool": "query_my_account_summary",
        "source_table": "users",
        "record_count": 1,
        "available": True,
        "contains_demo_data": False,
    }
    return summary, source, None


def _exec_prepare_crop_listing_draft(
    _db: Session, user: User, raw_args: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any], CropCreateRequest | None]:
    if user.role != "farmer":
        result = {
            "ready_for_confirmation": False,
            "error": f"Only farmers can list crops (current role: '{user.role}').",
        }
        return result, {
            "tool": "prepare_crop_listing_draft",
            "source_table": "crop_listings_validation",
            "record_count": 0,
            "available": False,
            "contains_demo_data": False,
        }, None

    draft_args = PrepareCropListingDraftArgs.model_validate(raw_args)
    candidate_data: dict[str, Any] = {
        "crop_name": draft_args.crop_name,
        "category": draft_args.category,
        "variety": draft_args.variety,
        "quantity": draft_args.quantity,
        "unit": draft_args.unit,
        "min_price_per_unit": draft_args.min_price_per_unit,
        "quality_grade": draft_args.quality_grade,
        "harvest_date": draft_args.harvest_date,
        "available_until": draft_args.available_until,
        "description": draft_args.description,
        "state": draft_args.state or user.state,
        "district": draft_args.district or user.district,
        "status": draft_args.status,
    }

    required_fields = (
        "crop_name",
        "category",
        "quantity",
        "unit",
        "min_price_per_unit",
        "quality_grade",
        "harvest_date",
        "state",
        "district",
    )
    missing = [f for f in required_fields if candidate_data.get(f) in (None, "")]
    if missing:
        result = {
            "ready_for_confirmation": False,
            "missing_fields": missing,
            "collected_so_far": {
                k: (v.isoformat() if isinstance(v, date) else str(v) if v is not None else None)
                for k, v in candidate_data.items()
                if v is not None
            },
            "note": "Ask the farmer for the remaining missing details before asking to confirm.",
        }
        return result, {
            "tool": "prepare_crop_listing_draft",
            "source_table": "crop_listings_validation",
            "record_count": 0,
            "available": False,
            "contains_demo_data": False,
        }, None

    try:
        validated = CropCreateRequest.model_validate(candidate_data)
    except ValidationError as exc:
        result = {
            "ready_for_confirmation": False,
            "validation_errors": [
                {"field": ".".join(str(p) for p in err["loc"]), "message": err["msg"]}
                for err in exc.errors()
            ],
            "note": "Ask the farmer to correct the invalid field values.",
        }
        return result, {
            "tool": "prepare_crop_listing_draft",
            "source_table": "crop_listings_validation",
            "record_count": 0,
            "available": False,
            "contains_demo_data": False,
        }, None

    result = {
        "ready_for_confirmation": True,
        "proposed_listing": validated.model_dump(mode="json"),
        "note": (
            "Draft is valid and ready. Show the farmer this summary and ask them to click "
            "'Confirm & Publish Crop' on the confirmation card. No database record has been created yet."
        ),
    }
    return result, {
        "tool": "prepare_crop_listing_draft",
        "source_table": "crop_listings_validation",
        "record_count": 1,
        "available": True,
        "contains_demo_data": False,
    }, validated


_TOOL_REGISTRY = {
    "query_my_crops": _exec_query_my_crops,
    "query_marketplace_listings": _exec_query_marketplace_listings,
    "query_mandi_prices": _exec_query_mandi_prices,
    "query_buyer_demand": _exec_query_buyer_demand,
    "query_group_pools": _exec_query_group_pools,
    "query_my_account_summary": _exec_query_my_account_summary,
    "prepare_crop_listing_draft": _exec_prepare_crop_listing_draft,
}


def _to_session_summary(db: Session, session: ChatSession) -> ChatSessionSummaryResponse:
    msg_count = int(
        db.scalar(select(func.count(ChatMessage.id)).where(ChatMessage.session_id == session.id))
        or 0
    )
    last_content = db.scalar(
        select(ChatMessage.content)
        .where(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.created_at.desc())
        .limit(1)
    )
    preview = None
    if last_content:
        cleaned = " ".join(last_content.split())
        preview = cleaned[:90] + ("..." if len(cleaned) > 90 else "")
    return ChatSessionSummaryResponse(
        id=session.id,
        title=session.title,
        language=session.language,  # type: ignore[arg-type]
        message_count=msg_count,
        last_message_preview=preview,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


def _get_owned_session_or_raise(db: Session, session_id: UUID, user: User) -> ChatSession:
    session = db.get(ChatSession, session_id)
    if session is None:
        raise AppException(
            detail="Chat session not found.",
            code="NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if session.user_id != user.id:
        raise AppException(
            detail="You do not have permission to access this chat session.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return session


def list_user_chat_sessions(db: Session, user: User) -> ChatSessionListResponse:
    sessions = db.scalars(
        select(ChatSession)
        .where(ChatSession.user_id == user.id)
        .order_by(ChatSession.updated_at.desc(), ChatSession.created_at.desc())
        .limit(30)
    ).all()
    return ChatSessionListResponse(
        configured=settings.is_ai_configured,
        model=settings.GEMINI_MODEL,
        items=[_to_session_summary(db, s) for s in sessions],
    )


def create_user_chat_session(
    db: Session, user: User, payload: AISessionCreateRequest
) -> ChatSessionDetailResponse:
    title = (payload.title or "Kisan Sahayak Chat").strip()[:140]
    session = ChatSession(user_id=user.id, language=payload.language, title=title)
    db.add(session)
    db.commit()
    db.refresh(session)
    return ChatSessionDetailResponse(
        configured=settings.is_ai_configured,
        model=settings.GEMINI_MODEL,
        session=_to_session_summary(db, session),
        messages=[],
    )


def get_user_chat_session_detail(
    db: Session, session_id: UUID, user: User
) -> ChatSessionDetailResponse:
    session = _get_owned_session_or_raise(db, session_id, user)
    messages = db.scalars(
        select(ChatMessage)
        .where(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.created_at.asc())
    ).all()
    return ChatSessionDetailResponse(
        configured=settings.is_ai_configured,
        model=settings.GEMINI_MODEL,
        session=_to_session_summary(db, session),
        messages=[ChatMessageResponse.model_validate(m) for m in messages],
    )


def delete_user_chat_session(db: Session, session_id: UUID, user: User) -> None:
    session = _get_owned_session_or_raise(db, session_id, user)
    db.delete(session)
    db.commit()


def _format_turn_prompt(history: list[ChatMessage], current_message: str) -> str:
    if not history:
        return current_message
    lines = ["Conversation history (oldest first):"]
    for msg in history[-10:]:
        role_label = "Farmer" if msg.sender == "user" else "Kisan Sahayak"
        lines.append(f"{role_label}: {msg.content}")
    lines.append(f"Farmer (current message): {current_message}")
    return "\n".join(lines)


def _extract_step_text(interaction: Any) -> str:
    direct = getattr(interaction, "output_text", None)
    if isinstance(direct, str) and direct.strip():
        return direct.strip()
    parts: list[str] = []
    for step in getattr(interaction, "steps", None) or []:
        if getattr(step, "type", None) == "model_output":
            for item in getattr(step, "content", None) or []:
                text = getattr(item, "text", None)
                if isinstance(text, str) and text.strip():
                    parts.append(text.strip())
    return "\n\n".join(parts).strip()


def run_kisan_sahayak_chat(
    db: Session, user: User, payload: AIChatRequest
) -> AIChatResponse:
    """Execute one grounded Kisan Sahayak AI turn with bounded PostgreSQL tool calls."""
    session: ChatSession | None = None
    if payload.session_id is not None:
        session = _get_owned_session_or_raise(db, payload.session_id, user)

    cleaned_message = payload.message.strip()
    if not cleaned_message:
        raise AppException(
            detail="Message cannot be empty.",
            code="VALIDATION_ERROR",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    direct_intent = classify_supported_intent(cleaned_message, include_listing_draft_phrases=False)
    if direct_intent is None and not settings.is_ai_configured:
        raise AppException(
            detail=(
                "Kisan Sahayak AI is not configured on the server (GEMINI_API_KEY is missing). "
                "Please ask an administrator to configure GEMINI_API_KEY."
            ),
            code="AI_NOT_CONFIGURED",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    prior_messages: list[ChatMessage] = []
    if session is None:
        title = " ".join(cleaned_message.split())[:80] or "Kisan Sahayak Chat"
        session = ChatSession(user_id=user.id, language=payload.language, title=title)
        db.add(session)
        db.flush()
    else:
        session.language = payload.language
        prior_messages = list(
            db.scalars(
                select(ChatMessage)
                .where(ChatMessage.session_id == session.id)
                .order_by(ChatMessage.created_at.asc())
            ).all()
        )
        if session.title == "Kisan Sahayak Chat" and not prior_messages:
            session.title = " ".join(cleaned_message.split())[:80] or session.title

    system_instruction = _build_system_instruction(user, payload.language)
    prompt_input = _format_turn_prompt(prior_messages, cleaned_message)

    tool_calls_used: list[str] = []
    data_sources_map: dict[str, dict[str, Any]] = {}
    contains_demo_data = False
    pending_crop_draft: CropCreateRequest | None = None
    total_calls = 0
    response_mode: ResponseMode = "gemini_ai"
    fallback_reason: str | None = None
    assistant_text = ""

    if direct_intent is not None:
        outcome = execute_deterministic_intent(
            db, user, direct_intent, payload.language, _TOOL_REGISTRY
        )
        assistant_text = outcome.content
        tool_calls_used = outcome.tool_calls_used
        contains_demo_data = outcome.contains_demo_data
        response_mode = "rule_based_fallback"
        fallback_reason = None
        for src in outcome.data_sources:
            src_copy = dict(src)
            src_copy["response_mode"] = response_mode
            data_sources_map[src_copy["tool"]] = src_copy
    else:
        try:
            client = create_genai_client()
            interaction = client.interactions.create(
                model=settings.GEMINI_MODEL,
                input=prompt_input,
                system_instruction=system_instruction,
                tools=_GEMINI_TOOL_DECLARATIONS,
                timeout=settings.AI_REQUEST_TIMEOUT_SECONDS,
            )

            for _round in range(settings.AI_MAX_TOOL_ROUNDS):
                steps = getattr(interaction, "steps", None) or []
                function_calls = [s for s in steps if getattr(s, "type", None) == "function_call"]
                if not function_calls:
                    break

                result_blocks: list[dict[str, Any]] = []
                for fc in function_calls:
                    total_calls += 1
                    if total_calls > settings.AI_MAX_TOOL_CALLS_PER_TURN:
                        raise AppException(
                            detail="AI assistant exceeded maximum tool calls allowed per request.",
                            code="AI_TOOL_LIMIT_EXCEEDED",
                            status_code=status.HTTP_502_BAD_GATEWAY,
                        )

                    tool_name = str(getattr(fc, "name", "") or "").strip()
                    call_id = getattr(fc, "id", None)
                    raw_args = getattr(fc, "arguments", None) or {}
                    if not isinstance(raw_args, dict):
                        raw_args = {}

                    executor = _TOOL_REGISTRY.get(tool_name)
                    if executor is None:
                        tool_result: dict[str, Any] = {
                            "error": f"Unknown or disallowed tool '{tool_name}'."
                        }
                    else:
                        try:
                            tool_result, source_meta, validated_draft = executor(db, user, raw_args)
                            tool_calls_used.append(tool_name)
                            data_sources_map[tool_name] = source_meta
                            if source_meta.get("contains_demo_data"):
                                contains_demo_data = True
                            if validated_draft is not None:
                                pending_crop_draft = validated_draft
                        except ValidationError as exc:
                            tool_calls_used.append(tool_name)
                            tool_result = {
                                "error": "Invalid tool arguments.",
                                "details": [err["msg"] for err in exc.errors()],
                            }

                    result_blocks.append(
                        {
                            "type": "function_result",
                            "name": tool_name,
                            "call_id": call_id,
                            "result": [{"type": "text", "text": json.dumps(tool_result, default=str)}],
                        }
                    )

                interaction = client.interactions.create(
                    model=settings.GEMINI_MODEL,
                    input=result_blocks,
                    system_instruction=system_instruction,
                    tools=_GEMINI_TOOL_DECLARATIONS,
                    previous_interaction_id=getattr(interaction, "id", None),
                    timeout=settings.AI_REQUEST_TIMEOUT_SECONDS,
                )

            remaining_calls = [
                s
                for s in (getattr(interaction, "steps", None) or [])
                if getattr(s, "type", None) == "function_call"
            ]
            if remaining_calls:
                raise AppException(
                    detail="AI assistant did not finish tool execution within the allowed turn limit.",
                    code="AI_TOOL_LIMIT_EXCEEDED",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )

            assistant_text = _extract_step_text(interaction)
            if not assistant_text:
                raise AppException(
                    detail="AI provider returned an empty response.",
                    code="AI_EMPTY_RESPONSE",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )
        except AppException:
            db.rollback()
            raise
        except SQLAlchemyError:
            db.rollback()
            raise
        except (TimeoutError, GenAIInteractionsTimeoutError) as exc:
            logger.warning("Gemini API timeout for user %s: %s", user.id, type(exc).__name__)
            fallback_intent = classify_supported_intent(
                cleaned_message, include_listing_draft_phrases=True
            )
            if fallback_intent is not None:
                outcome = execute_deterministic_intent(
                    db, user, fallback_intent, payload.language, _TOOL_REGISTRY
                )
                assistant_text = outcome.content
                tool_calls_used = outcome.tool_calls_used
                contains_demo_data = outcome.contains_demo_data
                response_mode = "rule_based_fallback"
                fallback_reason = "AI_TIMEOUT"
                for src in outcome.data_sources:
                    src_copy = dict(src)
                    src_copy["response_mode"] = response_mode
                    src_copy["fallback_reason"] = fallback_reason
                    data_sources_map[src_copy["tool"]] = src_copy
            else:
                db.rollback()
                raise AppException(
                    detail="Kisan Sahayak AI timed out waiting for the model provider. Please retry.",
                    code="AI_TIMEOUT",
                    status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                ) from exc
        except Exception as exc:
            logger.warning("Gemini API provider error for user %s: %s", user.id, type(exc).__name__)
            fallback_intent = classify_supported_intent(
                cleaned_message, include_listing_draft_phrases=True
            )
            if fallback_intent is not None:
                outcome = execute_deterministic_intent(
                    db, user, fallback_intent, payload.language, _TOOL_REGISTRY
                )
                assistant_text = outcome.content
                tool_calls_used = outcome.tool_calls_used
                contains_demo_data = outcome.contains_demo_data
                response_mode = "rule_based_fallback"
                fallback_reason = "AI_PROVIDER_ERROR"
                for src in outcome.data_sources:
                    src_copy = dict(src)
                    src_copy["response_mode"] = response_mode
                    src_copy["fallback_reason"] = fallback_reason
                    data_sources_map[src_copy["tool"]] = src_copy
            else:
                db.rollback()
                raise AppException(
                    detail="Unable to reach Kisan Sahayak AI provider right now. Please try again shortly.",
                    code="AI_PROVIDER_ERROR",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                ) from exc

    user_msg = ChatMessage(
        session_id=session.id,
        sender="user",
        content=cleaned_message,
        language=payload.language,
        tool_calls_used=[],
        data_sources=[],
        contains_demo_data=False,
    )
    assistant_msg = ChatMessage(
        session_id=session.id,
        sender="assistant",
        content=assistant_text,
        language=payload.language,
        tool_calls_used=tool_calls_used,
        data_sources=list(data_sources_map.values()),
        contains_demo_data=contains_demo_data,
    )
    db.add(user_msg)
    db.add(assistant_msg)
    db.commit()
    db.refresh(session)
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    return AIChatResponse(
        session=_to_session_summary(db, session),
        user_message=ChatMessageResponse.model_validate(user_msg),
        assistant_message=ChatMessageResponse.model_validate(assistant_msg),
        pending_crop_draft=pending_crop_draft,
        model=settings.GEMINI_MODEL if response_mode == "gemini_ai" else "rule-based-fallback",
        response_mode=response_mode,
        fallback_reason=fallback_reason,
    )


def confirm_crop_listing_in_session(
    db: Session, session_id: UUID, farmer: User, payload: CropCreateRequest
) -> AIConfirmCropResponse:
    """Persist an explicitly confirmed guided crop draft using the standard crop service."""
    session = _get_owned_session_or_raise(db, session_id, farmer)
    created_crop = create_crop_listing(db, farmer, payload)

    if session.language == "hi":
        confirm_text = (
            f"आपकी फसल '{created_crop.crop_name}' ({created_crop.quantity} {created_crop.unit} @ "
            f"₹{created_crop.min_price_per_unit}/{created_crop.unit}, स्थिति: {created_crop.status}) "
            f"सफलतापूर्वक Agrimart डेटाबेस में सहेजी गई है। (Listing ID: {created_crop.id})"
        )
    elif session.language == "mr":
        confirm_text = (
            f"तुमचे पीक '{created_crop.crop_name}' ({created_crop.quantity} {created_crop.unit} @ "
            f"₹{created_crop.min_price_per_unit}/{created_crop.unit}, स्थिती: {created_crop.status}) "
            f"Agrimart डेटाबेसमध्ये यशस्वीरित्या जतन झाले आहे. (Listing ID: {created_crop.id})"
        )
    else:
        confirm_text = (
            f"Confirmed and saved your crop listing '{created_crop.crop_name}' "
            f"({created_crop.quantity} {created_crop.unit} at ₹{created_crop.min_price_per_unit}/{created_crop.unit}, "
            f"status: {created_crop.status}) in Agrimart PostgreSQL. (Listing ID: {created_crop.id})"
        )

    assistant_msg = ChatMessage(
        session_id=session.id,
        sender="assistant",
        content=confirm_text,
        language=session.language,
        tool_calls_used=["confirm_crop_listing"],
        data_sources=[
            {
                "tool": "confirm_crop_listing",
                "source_table": "crop_listings",
                "record_count": 1,
                "available": True,
                "contains_demo_data": False,
            }
        ],
        contains_demo_data=False,
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(session)
    db.refresh(assistant_msg)

    return AIConfirmCropResponse(
        session=_to_session_summary(db, session),
        crop=created_crop,
        assistant_message=ChatMessageResponse.model_validate(assistant_msg),
    )
