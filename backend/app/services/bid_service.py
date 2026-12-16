from datetime import datetime, timezone
from decimal import Decimal
import math
from uuid import UUID

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.exceptions import AppException
from app.db.base import utc_now
from app.models.bid import Bid, BidNegotiation
from app.models.crop import CropListing
from app.models.user import BuyerProfile, User
from app.schemas.bid import (
    BidCropSummary,
    BidDecisionRequest,
    BidDetailResponse,
    BidNegotiationResponse,
    BidStatus,
    BidSummaryResponse,
    CounterofferRequest,
    PlaceBidRequest,
    PublicBuyerSummary,
)
from app.schemas.common import PaginatedResponse
from app.services import crop_service, marketplace_service, notification_service

ACTIVE_BID_STATUSES = {"pending", "countered"}
TERMINAL_BID_STATUSES = {"accepted", "rejected", "withdrawn", "expired"}


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _compute_total(price: Decimal, quantity: Decimal) -> Decimal:
    return (price * quantity).quantize(Decimal("0.01"))


def _build_public_buyer_summary(buyer: User) -> PublicBuyerSummary:
    bp = buyer.buyer_profile
    return PublicBuyerSummary(
        display_name=buyer.full_name,
        business_name=bp.business_name if bp is not None else None,
        business_type=bp.business_type if bp is not None else None,
        district=buyer.district,
        state=buyer.state,
        verification_status=buyer.verification_status,  # type: ignore[arg-type]
    )


def _build_crop_summary(crop: CropListing) -> BidCropSummary:
    return BidCropSummary(
        id=crop.id,
        crop_name=crop.crop_name,
        category=crop.category,
        variety=crop.variety,
        unit=crop.unit,  # type: ignore[arg-type]
        asking_price_per_unit=crop.min_price_per_unit,
        available_quantity=crop.quantity,
        quality_grade=crop.quality_grade,  # type: ignore[arg-type]
        status=crop.status,  # type: ignore[arg-type]
        district=crop.district,
        state=crop.state,
        image_urls=list(crop.image_urls or []),
        is_demo=crop.is_demo,
    )


def _ordered_negotiations(bid: Bid) -> list[BidNegotiation]:
    return sorted(bid.negotiations, key=lambda item: (_as_utc(item.created_at), str(item.id)))


def _to_negotiation_response(
    event: BidNegotiation, current_user_id: UUID
) -> BidNegotiationResponse:
    return BidNegotiationResponse(
        id=event.id,
        bid_id=event.bid_id,
        actor_role=event.sender_role,  # type: ignore[arg-type]
        actor_name=event.sender.full_name if event.sender else event.sender_role.title(),
        is_self=event.sender_id == current_user_id,
        action=event.action,  # type: ignore[arg-type]
        proposed_price_per_unit=event.proposed_price_per_unit,
        proposed_quantity=event.proposed_quantity,
        note=event.note,
        created_at=event.created_at,
    )


def _to_bid_summary(bid: Bid) -> BidSummaryResponse:
    crop = bid.listing
    if crop is None:
        raise AppException(
            detail="Group pool bids are not managed on this listing endpoint.",
            code="POOL_BID_NOT_SUPPORTED",
            status_code=status.HTTP_409_CONFLICT,
        )
    ordered = _ordered_negotiations(bid)
    latest_neg_id = ordered[-1].id if ordered else None
    linked_order = bid.order

    return BidSummaryResponse(
        id=bid.id,
        status=bid.status,  # type: ignore[arg-type]
        last_actor_role=bid.last_actor_role,  # type: ignore[arg-type]
        offered_price_per_unit=bid.offered_price_per_unit,
        quantity_requested=bid.quantity_requested,
        total_amount=bid.total_amount,
        message=bid.message,
        awaiting_order_processing=(bid.status == "accepted" and linked_order is None),
        order_id=linked_order.id if linked_order is not None else None,
        order_number=linked_order.order_number if linked_order is not None else None,
        expires_at=bid.expires_at,
        created_at=bid.created_at,
        updated_at=bid.updated_at,
        crop=_build_crop_summary(crop),
        farmer=marketplace_service._build_public_farmer_summary(crop.farmer),
        buyer=_build_public_buyer_summary(bid.buyer),
        latest_negotiation_id=latest_neg_id,
    )


def _to_bid_detail(bid: Bid, current_user_id: UUID) -> BidDetailResponse:
    summary = _to_bid_summary(bid)
    ordered = _ordered_negotiations(bid)
    return BidDetailResponse(
        **summary.model_dump(),
        negotiation_history=[
            _to_negotiation_response(event, current_user_id) for event in ordered
        ],
    )


def _load_hydrated_bid_or_404(db: Session, bid_id: UUID) -> Bid:
    bid = db.scalar(
        select(Bid)
        .options(
            joinedload(Bid.listing).joinedload(CropListing.farmer).joinedload(User.farmer_profile),
            joinedload(Bid.buyer).joinedload(User.buyer_profile),
            joinedload(Bid.negotiations).joinedload(BidNegotiation.sender),
            joinedload(Bid.order),
        )
        .where(Bid.id == bid_id)
    )
    if bid is None:
        raise AppException(
            detail="Bid not found.",
            code="BID_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if bid.listing is None:
        raise AppException(
            detail="Only crop listing bids are supported in Phase 6.",
            code="POOL_BID_NOT_SUPPORTED",
            status_code=status.HTTP_409_CONFLICT,
        )
    return bid


def _lock_crop_and_bid(db: Session, bid_id: UUID) -> tuple[CropListing, Bid]:
    """
    Acquire row locks in strict canonical hierarchy:
    crop_listings -> bids -> bid_negotiations.

    Never locks `bids` before `crop_listings`, eliminating lock-inversion
    deadlocks with farmer listing mutations under PostgreSQL READ COMMITTED.
    """
    bid_meta = db.execute(
        select(Bid.id, Bid.listing_id).where(Bid.id == bid_id)
    ).first()
    if bid_meta is None:
        raise AppException(
            detail="Bid not found.",
            code="BID_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if bid_meta.listing_id is None:
        raise AppException(
            detail="Group pool bids are not supported in Phase 6.",
            code="POOL_BID_NOT_SUPPORTED",
            status_code=status.HTTP_409_CONFLICT,
        )

    crop = crop_service.lock_crop_for_transaction(db, bid_meta.listing_id)
    bid = db.scalar(
        select(Bid)
        .where(Bid.id == bid_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if bid is None:
        raise AppException(
            detail="Bid not found.",
            code="BID_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if (
        bid.expires_at is not None
        and _as_utc(bid.expires_at) <= utc_now()
        and bid.status in ACTIVE_BID_STATUSES
    ):
        bid.status = "expired"
        db.add(bid)
        db.commit()
        raise AppException(
            detail="This bid has expired and can no longer be modified.",
            code="BID_EXPIRED",
            status_code=status.HTTP_409_CONFLICT,
        )

    return crop, bid


def _ensure_listing_eligible_for_bidding(crop: CropListing) -> None:
    if crop.farmer is None or not crop.farmer.is_active:
        raise AppException(
            detail="This crop listing is no longer available.",
            code="LISTING_UNAVAILABLE",
            status_code=status.HTTP_409_CONFLICT,
        )
    if crop.moderation_status != "clear":
        raise AppException(
            detail="This crop listing is currently unavailable due to moderation review.",
            code="LISTING_UNAVAILABLE",
            status_code=status.HTTP_409_CONFLICT,
        )
    if crop.status in ("draft", "archived"):
        raise AppException(
            detail="Cannot place or negotiate a bid on a private or archived listing.",
            code="LISTING_UNAVAILABLE",
            status_code=status.HTTP_409_CONFLICT,
        )
    if crop.status != "active" or crop.quantity <= Decimal("0"):
        raise AppException(
            detail=f"Listing is currently '{crop.status}' with {crop.quantity} available and is unavailable for bidding.",
            code="LISTING_UNAVAILABLE",
            status_code=status.HTTP_409_CONFLICT,
        )


def _ensure_bid_active(bid: Bid) -> None:
    if bid.status in TERMINAL_BID_STATUSES:
        raise AppException(
            detail=f"Bid is already in terminal status '{bid.status}'.",
            code="INVALID_BID_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )


def place_bid(db: Session, buyer: User, payload: PlaceBidRequest) -> BidDetailResponse:
    """Create a new buyer bid and initial immutable negotiation event under parent crop lock."""
    crop = crop_service.lock_crop_for_transaction(db, payload.listing_id)

    if crop.farmer_id == buyer.id:
        raise AppException(
            detail="You cannot place a bid on your own crop listing.",
            code="SELF_BID_FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    _ensure_listing_eligible_for_bidding(crop)

    if payload.quantity_requested > crop.quantity:
        raise AppException(
            detail=f"Requested quantity ({payload.quantity_requested}) exceeds available listing quantity ({crop.quantity} {crop.unit}).",
            code="INSUFFICIENT_LISTING_QUANTITY",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    clean_note = _clean_text(payload.message)
    total_amount = _compute_total(payload.offered_price_per_unit, payload.quantity_requested)

    bid = Bid(
        listing_id=crop.id,
        buyer_id=buyer.id,
        quantity_requested=payload.quantity_requested,
        offered_price_per_unit=payload.offered_price_per_unit,
        total_amount=total_amount,
        message=clean_note,
        status="pending",
        last_actor_role="buyer",
    )
    db.add(bid)
    db.flush()

    db.add(
        BidNegotiation(
            bid_id=bid.id,
            sender_id=buyer.id,
            sender_role="buyer",
            action="offer",
            proposed_price_per_unit=payload.offered_price_per_unit,
            proposed_quantity=payload.quantity_requested,
            note=clean_note,
        )
    )

    notification_service.create_notification(
        db,
        user_id=crop.farmer_id,
        notif_type="bid_placed",
        title=f"New bid on {crop.crop_name}",
        message=(
            f"{buyer.full_name} offered ₹{payload.offered_price_per_unit}/{crop.unit} "
            f"for {payload.quantity_requested} {crop.unit}."
        ),
        reference_type="bid",
        reference_id=bid.id,
    )

    db.commit()
    hydrated = _load_hydrated_bid_or_404(db, bid.id)
    return _to_bid_detail(hydrated, buyer.id)


def list_buyer_bids(
    db: Session,
    buyer: User,
    status_filter: BidStatus | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 12,
) -> PaginatedResponse[BidSummaryResponse]:
    """List bids submitted by the authenticated buyer with SQL filtering and pagination."""
    conditions = [Bid.buyer_id == buyer.id, Bid.listing_id.is_not(None)]
    if status_filter:
        conditions.append(Bid.status == status_filter)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                CropListing.crop_name.ilike(pattern),
                CropListing.variety.ilike(pattern),
                CropListing.district.ilike(pattern),
                User.full_name.ilike(pattern),
            )
        )

    total = int(
        db.scalar(
            select(func.count(Bid.id))
            .select_from(Bid)
            .join(CropListing, Bid.listing_id == CropListing.id)
            .join(User, CropListing.farmer_id == User.id)
            .where(*conditions)
        )
        or 0
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    rows = db.scalars(
        select(Bid)
        .join(CropListing, Bid.listing_id == CropListing.id)
        .join(User, CropListing.farmer_id == User.id)
        .options(
            joinedload(Bid.listing).joinedload(CropListing.farmer).joinedload(User.farmer_profile),
            joinedload(Bid.buyer).joinedload(User.buyer_profile),
            selectinload(Bid.negotiations).joinedload(BidNegotiation.sender),
            joinedload(Bid.order),
        )
        .where(*conditions)
        .order_by(Bid.updated_at.desc(), Bid.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse[BidSummaryResponse](
        items=[_to_bid_summary(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def list_farmer_bids(
    db: Session,
    farmer: User,
    status_filter: BidStatus | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 12,
) -> PaginatedResponse[BidSummaryResponse]:
    """List incoming bids attached to crop listings owned by the authenticated farmer."""
    conditions = [CropListing.farmer_id == farmer.id, Bid.listing_id.is_not(None)]
    if status_filter:
        conditions.append(Bid.status == status_filter)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                CropListing.crop_name.ilike(pattern),
                CropListing.variety.ilike(pattern),
                User.full_name.ilike(pattern),
                BuyerProfile.business_name.ilike(pattern),
            )
        )

    total = int(
        db.scalar(
            select(func.count(Bid.id))
            .select_from(Bid)
            .join(CropListing, Bid.listing_id == CropListing.id)
            .join(User, Bid.buyer_id == User.id)
            .outerjoin(BuyerProfile, BuyerProfile.user_id == User.id)
            .where(*conditions)
        )
        or 0
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    rows = db.scalars(
        select(Bid)
        .join(CropListing, Bid.listing_id == CropListing.id)
        .join(User, Bid.buyer_id == User.id)
        .outerjoin(BuyerProfile, BuyerProfile.user_id == User.id)
        .options(
            joinedload(Bid.listing).joinedload(CropListing.farmer).joinedload(User.farmer_profile),
            joinedload(Bid.buyer).joinedload(User.buyer_profile),
            selectinload(Bid.negotiations).joinedload(BidNegotiation.sender),
            joinedload(Bid.order),
        )
        .where(*conditions)
        .order_by(Bid.updated_at.desc(), Bid.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse[BidSummaryResponse](
        items=[_to_bid_summary(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_buyer_bid_detail(db: Session, buyer: User, bid_id: UUID) -> BidDetailResponse:
    bid = _load_hydrated_bid_or_404(db, bid_id)
    if bid.buyer_id != buyer.id:
        raise AppException(
            detail="You do not have permission to view another buyer's bid.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return _to_bid_detail(bid, buyer.id)


def get_farmer_bid_detail(db: Session, farmer: User, bid_id: UUID) -> BidDetailResponse:
    bid = _load_hydrated_bid_or_404(db, bid_id)
    assert bid.listing is not None
    if bid.listing.farmer_id != farmer.id:
        raise AppException(
            detail="You do not have permission to view bids on another farmer's listing.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return _to_bid_detail(bid, farmer.id)


def get_bid_history(
    db: Session, user: User, bid_id: UUID
) -> list[BidNegotiationResponse]:
    """Return immutable chronological negotiation events for bid participants (or admin)."""
    bid = _load_hydrated_bid_or_404(db, bid_id)
    assert bid.listing is not None
    if (
        bid.buyer_id != user.id
        and bid.listing.farmer_id != user.id
        and user.role != "admin"
    ):
        raise AppException(
            detail="You do not have permission to view this bid negotiation history.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return [
        _to_negotiation_response(event, user.id)
        for event in _ordered_negotiations(bid)
    ]


def withdraw_bid(
    db: Session,
    buyer: User,
    bid_id: UUID,
    payload: BidDecisionRequest | None = None,
) -> BidDetailResponse:
    """Allow buyer to withdraw an active pending or countered bid."""
    crop, bid = _lock_crop_and_bid(db, bid_id)
    if bid.buyer_id != buyer.id:
        raise AppException(
            detail="You do not have permission to withdraw another buyer's bid.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    _ensure_bid_active(bid)

    clean_note = _clean_text(payload.message if payload else None)
    bid.status = "withdrawn"
    bid.last_actor_role = "buyer"
    if clean_note:
        bid.message = clean_note

    db.add(
        BidNegotiation(
            bid_id=bid.id,
            sender_id=buyer.id,
            sender_role="buyer",
            action="withdraw",
            proposed_price_per_unit=bid.offered_price_per_unit,
            proposed_quantity=bid.quantity_requested,
            note=clean_note,
        )
    )
    notification_service.create_notification(
        db,
        user_id=crop.farmer_id,
        notif_type="bid_withdrawn",
        title=f"Bid withdrawn on {crop.crop_name}",
        message=f"{buyer.full_name} withdrew their offer of ₹{bid.offered_price_per_unit}/{crop.unit}.",
        reference_type="bid",
        reference_id=bid.id,
    )

    db.commit()
    return _to_bid_detail(_load_hydrated_bid_or_404(db, bid.id), buyer.id)


def submit_buyer_counteroffer(
    db: Session,
    buyer: User,
    bid_id: UUID,
    payload: CounterofferRequest,
) -> BidDetailResponse:
    """Allow buyer to submit a revised offer in response to a farmer counteroffer."""
    crop, bid = _lock_crop_and_bid(db, bid_id)
    if bid.buyer_id != buyer.id:
        raise AppException(
            detail="You do not have permission to respond to another buyer's bid.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    _ensure_bid_active(bid)
    _ensure_listing_eligible_for_bidding(crop)

    if bid.status != "countered" or bid.last_actor_role != "farmer":
        raise AppException(
            detail="You can only submit a revised offer after the farmer sends a counteroffer.",
            code="AWAITING_FARMER_RESPONSE",
            status_code=status.HTTP_409_CONFLICT,
        )

    new_qty = payload.proposed_quantity or bid.quantity_requested
    if new_qty > crop.quantity:
        raise AppException(
            detail=f"Requested quantity ({new_qty}) exceeds available listing quantity ({crop.quantity} {crop.unit}).",
            code="INSUFFICIENT_LISTING_QUANTITY",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    clean_note = _clean_text(payload.message)
    bid.offered_price_per_unit = payload.proposed_price_per_unit
    bid.quantity_requested = new_qty
    bid.total_amount = _compute_total(payload.proposed_price_per_unit, new_qty)
    bid.message = clean_note
    bid.status = "countered"
    bid.last_actor_role = "buyer"

    db.add(
        BidNegotiation(
            bid_id=bid.id,
            sender_id=buyer.id,
            sender_role="buyer",
            action="counter",
            proposed_price_per_unit=payload.proposed_price_per_unit,
            proposed_quantity=new_qty,
            note=clean_note,
        )
    )
    notification_service.create_notification(
        db,
        user_id=crop.farmer_id,
        notif_type="bid_countered",
        title=f"Revised buyer offer on {crop.crop_name}",
        message=(
            f"{buyer.full_name} sent a revised offer of "
            f"₹{payload.proposed_price_per_unit}/{crop.unit} for {new_qty} {crop.unit}."
        ),
        reference_type="bid",
        reference_id=bid.id,
    )

    db.commit()
    return _to_bid_detail(_load_hydrated_bid_or_404(db, bid.id), buyer.id)


def _get_latest_farmer_counteroffer(
    db: Session, bid: Bid, negotiation_id: UUID
) -> BidNegotiation:
    target = db.scalar(
        select(BidNegotiation).where(
            BidNegotiation.id == negotiation_id,
            BidNegotiation.bid_id == bid.id,
        )
    )
    if target is None:
        raise AppException(
            detail="Negotiation event not found for this bid.",
            code="NEGOTIATION_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    latest = db.scalar(
        select(BidNegotiation)
        .where(BidNegotiation.bid_id == bid.id)
        .order_by(BidNegotiation.created_at.desc(), BidNegotiation.id.desc())
        .limit(1)
    )
    if (
        latest is None
        or latest.id != negotiation_id
        or latest.action != "counter"
        or latest.sender_role != "farmer"
    ):
        raise AppException(
            detail="This counteroffer is no longer the active negotiation turn.",
            code="STALE_NEGOTIATION_STATE",
            status_code=status.HTTP_409_CONFLICT,
        )
    return latest


def accept_farmer_counteroffer(
    db: Session,
    buyer: User,
    bid_id: UUID,
    negotiation_id: UUID,
    payload: BidDecisionRequest | None = None,
) -> BidDetailResponse:
    """Allow buyer to accept the active farmer counteroffer, recording an accepted agreement."""
    crop, bid = _lock_crop_and_bid(db, bid_id)
    if bid.buyer_id != buyer.id:
        raise AppException(
            detail="You do not have permission to accept on another buyer's bid.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    _ensure_bid_active(bid)
    _ensure_listing_eligible_for_bidding(crop)

    if bid.status != "countered" or bid.last_actor_role != "farmer":
        raise AppException(
            detail="No active farmer counteroffer is awaiting your acceptance.",
            code="AWAITING_FARMER_RESPONSE",
            status_code=status.HTTP_409_CONFLICT,
        )

    latest = _get_latest_farmer_counteroffer(db, bid, negotiation_id)
    if latest.proposed_quantity > crop.quantity:
        raise AppException(
            detail=f"Counteroffer quantity ({latest.proposed_quantity}) exceeds available listing quantity ({crop.quantity} {crop.unit}).",
            code="INSUFFICIENT_LISTING_QUANTITY",
            status_code=status.HTTP_409_CONFLICT,
        )

    clean_note = _clean_text(payload.message if payload else None)
    bid.offered_price_per_unit = latest.proposed_price_per_unit
    bid.quantity_requested = latest.proposed_quantity
    bid.total_amount = _compute_total(latest.proposed_price_per_unit, latest.proposed_quantity)
    bid.status = "accepted"
    bid.last_actor_role = "buyer"
    if clean_note:
        bid.message = clean_note

    db.add(
        BidNegotiation(
            bid_id=bid.id,
            sender_id=buyer.id,
            sender_role="buyer",
            action="accept",
            proposed_price_per_unit=bid.offered_price_per_unit,
            proposed_quantity=bid.quantity_requested,
            note=clean_note,
        )
    )
    notification_service.create_notification(
        db,
        user_id=crop.farmer_id,
        notif_type="bid_accepted",
        title=f"Counteroffer accepted on {crop.crop_name}",
        message=(
            f"{buyer.full_name} accepted your counteroffer of "
            f"₹{bid.offered_price_per_unit}/{crop.unit} ({bid.quantity_requested} {crop.unit}). "
            "Agreement is awaiting Phase 7 order processing."
        ),
        reference_type="bid",
        reference_id=bid.id,
    )

    db.commit()
    return _to_bid_detail(_load_hydrated_bid_or_404(db, bid.id), buyer.id)


def reject_farmer_counteroffer(
    db: Session,
    buyer: User,
    bid_id: UUID,
    negotiation_id: UUID,
    payload: BidDecisionRequest | None = None,
) -> BidDetailResponse:
    """Allow buyer to reject the active farmer counteroffer, terminating the bid."""
    crop, bid = _lock_crop_and_bid(db, bid_id)
    if bid.buyer_id != buyer.id:
        raise AppException(
            detail="You do not have permission to reject on another buyer's bid.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    _ensure_bid_active(bid)

    if bid.status != "countered" or bid.last_actor_role != "farmer":
        raise AppException(
            detail="No active farmer counteroffer is awaiting your decision.",
            code="AWAITING_FARMER_RESPONSE",
            status_code=status.HTTP_409_CONFLICT,
        )

    latest = _get_latest_farmer_counteroffer(db, bid, negotiation_id)
    clean_note = _clean_text(payload.message if payload else None)

    bid.status = "rejected"
    bid.last_actor_role = "buyer"
    if clean_note:
        bid.message = clean_note

    db.add(
        BidNegotiation(
            bid_id=bid.id,
            sender_id=buyer.id,
            sender_role="buyer",
            action="reject",
            proposed_price_per_unit=latest.proposed_price_per_unit,
            proposed_quantity=latest.proposed_quantity,
            note=clean_note,
        )
    )
    notification_service.create_notification(
        db,
        user_id=crop.farmer_id,
        notif_type="bid_rejected",
        title=f"Counteroffer declined on {crop.crop_name}",
        message=f"{buyer.full_name} declined your counteroffer of ₹{latest.proposed_price_per_unit}/{crop.unit}.",
        reference_type="bid",
        reference_id=bid.id,
    )

    db.commit()
    return _to_bid_detail(_load_hydrated_bid_or_404(db, bid.id), buyer.id)


def accept_bid_by_farmer(
    db: Session,
    farmer: User,
    bid_id: UUID,
    payload: BidDecisionRequest | None = None,
) -> BidDetailResponse:
    """
    Allow listing owner farmer to accept a pending bid or buyer's revised offer.

    Records an accepted commercial agreement (without deducting crop inventory or
    creating a Phase 7 Order).
    """
    crop, bid = _lock_crop_and_bid(db, bid_id)
    if crop.farmer_id != farmer.id:
        raise AppException(
            detail="You do not have permission to accept bids on another farmer's listing.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    _ensure_bid_active(bid)
    _ensure_listing_eligible_for_bidding(crop)

    if bid.last_actor_role != "buyer":
        raise AppException(
            detail="Awaiting buyer response to your counteroffer before acceptance.",
            code="AWAITING_BUYER_RESPONSE",
            status_code=status.HTTP_409_CONFLICT,
        )

    if bid.quantity_requested > crop.quantity:
        raise AppException(
            detail=f"Requested quantity ({bid.quantity_requested}) exceeds available listing quantity ({crop.quantity} {crop.unit}).",
            code="INSUFFICIENT_LISTING_QUANTITY",
            status_code=status.HTTP_409_CONFLICT,
        )

    clean_note = _clean_text(payload.message if payload else None)
    bid.status = "accepted"
    bid.last_actor_role = "farmer"
    if clean_note:
        bid.message = clean_note

    db.add(
        BidNegotiation(
            bid_id=bid.id,
            sender_id=farmer.id,
            sender_role="farmer",
            action="accept",
            proposed_price_per_unit=bid.offered_price_per_unit,
            proposed_quantity=bid.quantity_requested,
            note=clean_note,
        )
    )
    notification_service.create_notification(
        db,
        user_id=bid.buyer_id,
        notif_type="bid_accepted",
        title=f"Bid accepted for {crop.crop_name}",
        message=(
            f"{farmer.full_name} accepted your offer of ₹{bid.offered_price_per_unit}/{crop.unit} "
            f"for {bid.quantity_requested} {crop.unit}. Agreement is awaiting order processing."
        ),
        reference_type="bid",
        reference_id=bid.id,
    )

    db.commit()
    return _to_bid_detail(_load_hydrated_bid_or_404(db, bid.id), farmer.id)


def reject_bid_by_farmer(
    db: Session,
    farmer: User,
    bid_id: UUID,
    payload: BidDecisionRequest | None = None,
) -> BidDetailResponse:
    """Allow listing owner farmer to reject an active pending or countered bid."""
    crop, bid = _lock_crop_and_bid(db, bid_id)
    if crop.farmer_id != farmer.id:
        raise AppException(
            detail="You do not have permission to reject bids on another farmer's listing.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    _ensure_bid_active(bid)

    clean_note = _clean_text(payload.message if payload else None)
    bid.status = "rejected"
    bid.last_actor_role = "farmer"
    if clean_note:
        bid.message = clean_note

    db.add(
        BidNegotiation(
            bid_id=bid.id,
            sender_id=farmer.id,
            sender_role="farmer",
            action="reject",
            proposed_price_per_unit=bid.offered_price_per_unit,
            proposed_quantity=bid.quantity_requested,
            note=clean_note,
        )
    )
    notification_service.create_notification(
        db,
        user_id=bid.buyer_id,
        notif_type="bid_rejected",
        title=f"Bid declined on {crop.crop_name}",
        message=f"{farmer.full_name} declined your offer of ₹{bid.offered_price_per_unit}/{crop.unit}.",
        reference_type="bid",
        reference_id=bid.id,
    )

    db.commit()
    return _to_bid_detail(_load_hydrated_bid_or_404(db, bid.id), farmer.id)


def submit_farmer_counteroffer(
    db: Session,
    farmer: User,
    bid_id: UUID,
    payload: CounterofferRequest,
) -> BidDetailResponse:
    """Allow listing owner farmer to counter an active buyer offer."""
    crop, bid = _lock_crop_and_bid(db, bid_id)
    if crop.farmer_id != farmer.id:
        raise AppException(
            detail="You do not have permission to counter bids on another farmer's listing.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    _ensure_bid_active(bid)
    _ensure_listing_eligible_for_bidding(crop)

    if bid.last_actor_role != "buyer":
        raise AppException(
            detail="Awaiting buyer response before sending another counteroffer.",
            code="AWAITING_BUYER_RESPONSE",
            status_code=status.HTTP_409_CONFLICT,
        )

    new_qty = payload.proposed_quantity or bid.quantity_requested
    if new_qty > crop.quantity:
        raise AppException(
            detail=f"Counteroffer quantity ({new_qty}) exceeds available listing quantity ({crop.quantity} {crop.unit}).",
            code="INSUFFICIENT_LISTING_QUANTITY",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    clean_note = _clean_text(payload.message)
    bid.offered_price_per_unit = payload.proposed_price_per_unit
    bid.quantity_requested = new_qty
    bid.total_amount = _compute_total(payload.proposed_price_per_unit, new_qty)
    bid.message = clean_note
    bid.status = "countered"
    bid.last_actor_role = "farmer"

    db.add(
        BidNegotiation(
            bid_id=bid.id,
            sender_id=farmer.id,
            sender_role="farmer",
            action="counter",
            proposed_price_per_unit=payload.proposed_price_per_unit,
            proposed_quantity=new_qty,
            note=clean_note,
        )
    )
    notification_service.create_notification(
        db,
        user_id=bid.buyer_id,
        notif_type="bid_countered",
        title=f"Counteroffer received for {crop.crop_name}",
        message=(
            f"{farmer.full_name} countered at ₹{payload.proposed_price_per_unit}/{crop.unit} "
            f"for {new_qty} {crop.unit}."
        ),
        reference_type="bid",
        reference_id=bid.id,
    )

    db.commit()
    return _to_bid_detail(_load_hydrated_bid_or_404(db, bid.id), farmer.id)
