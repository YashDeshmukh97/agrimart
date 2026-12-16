from datetime import datetime, timezone
from decimal import Decimal
import math
import threading
from typing import TYPE_CHECKING
from uuid import UUID

from fastapi import status
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.exceptions import AppException
from app.db.base import utc_now
from app.models.bid import Bid
from app.models.crop import CropListing
from app.models.order import Order, OrderHistory
from app.models.pool import GroupOrderAllocation, GroupPool, GroupPoolMember
from app.models.user import BuyerProfile, User
from app.schemas.common import PaginatedResponse
from app.schemas.order import (
    ConvertBidToOrderRequest,
    FarmerNextOrderStatus,
    OrderCancelRequest,
    OrderDecisionNoteRequest,
    OrderDetailResponse,
    OrderHistoryResponse,
    OrderStatus,
    OrderSummaryResponse,
)
from app.services import bid_service, crop_service, marketplace_service, notification_service

if TYPE_CHECKING:
    from app.services.payment_providers.base import PaymentProvider

CANCELLABLE_ORDER_STATUSES = {"placed", "confirmed", "processing"}
TERMINAL_ORDER_STATUSES = {"completed", "cancelled"}

FARMER_ORDER_TRANSITIONS: dict[str, set[str]] = {
    "placed": {"confirmed"},
    "confirmed": {"processing"},
    "processing": {"ready_for_pickup"},
    "ready_for_pickup": {"dispatched"},
    "dispatched": {"delivered"},
}

_sqlite_seq_lock = threading.Lock()


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _next_order_number(db: Session) -> str:
    """
    Generate a concurrency-safe human-readable order number (MM-YYYY-NNNNNN).

    Uses PostgreSQL's atomic `order_number_seq` sequence in production/PostgreSQL
    tests, and a process-local lock + suffix on SQLite test databases.
    """
    year = utc_now().year
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        seq_val = db.execute(text("SELECT nextval('order_number_seq')")).scalar_one()
        return f"MM-{year}-{int(seq_val):06d}"

    with _sqlite_seq_lock:
        existing_max = db.scalar(
            select(func.count(Order.id)).where(
                Order.order_number.like(f"MM-{year}-%")
            )
        )
        candidate = int(existing_max or 0) + 1
        while (
            db.scalar(
                select(Order.id).where(
                    Order.order_number == f"MM-{year}-{candidate:06d}"
                )
            )
            is not None
        ):
            candidate += 1
        return f"MM-{year}-{candidate:06d}"


def _ordered_history(order: Order) -> list[OrderHistory]:
    return sorted(order.history, key=lambda h: (_as_utc(h.created_at), str(h.id)))


def _to_history_response(
    event: OrderHistory, current_user_id: UUID
) -> OrderHistoryResponse:
    return OrderHistoryResponse(
        id=event.id,
        order_id=event.order_id,
        actor_role=event.actor_role,  # type: ignore[arg-type]
        actor_name=event.actor.full_name if event.actor else event.actor_role.title(),
        is_self=event.actor_id == current_user_id,
        previous_status=event.previous_status,
        new_status=event.new_status,
        action=event.action,
        note=event.note,
        created_at=event.created_at,
    )


def _farmer_has_order_access(order: Order, user_id: UUID) -> bool:
    if order.farmer_id == user_id:
        return True
    if order.pool is not None and order.pool.creator_id == user_id:
        return True
    return any(a.farmer_id == user_id for a in (order.allocations or []))


def _farmer_can_manage_order(order: Order, user_id: UUID) -> bool:
    if order.farmer_id == user_id:
        return True
    if order.pool is not None and order.pool.creator_id == user_id:
        return True
    return False


def _to_order_summary(
    order: Order,
    *,
    current_user_id: UUID | None = None,
) -> OrderSummaryResponse:
    crop_imgs = list(order.listing.image_urls or []) if order.listing is not None else []
    farmer_summary = (
        marketplace_service._build_public_farmer_summary(order.farmer)
        if order.farmer is not None
        else None
    )
    is_group = order.pool_id is not None
    pool_title = order.pool.title if order.pool is not None else None
    allocs = list(order.allocations or [])
    origin_districts = sorted(
        {
            f"{a.farmer.district}, {a.farmer.state}"
            for a in allocs
            if a.farmer is not None
        }
    )
    multi_origin_notice: str | None = None
    if is_group:
        if origin_districts:
            multi_origin_notice = (
                f"Collective pool order across {len(allocs)} participating farmer(s) "
                f"({'; '.join(origin_districts)}). Pickup coordination across origins applies."
            )
        else:
            multi_origin_notice = "Collective pool order coordinated by the selling pool organizer."

    my_alloc_resp = None
    if current_user_id is not None and is_group:
        my_alloc = next((a for a in allocs if a.farmer_id == current_user_id), None)
        if my_alloc is not None:
            from app.services import pool_service

            my_alloc_resp = pool_service._build_allocation_response(
                my_alloc, pool_title=pool_title
            )

    return OrderSummaryResponse(
        id=order.id,
        order_number=order.order_number,
        bid_id=order.bid_id,
        listing_id=order.listing_id,
        crop_name=order.crop_name,
        crop_category=order.crop_category
        or (order.listing.category if order.listing is not None else None),
        crop_variety=order.crop_variety
        or (order.listing.variety if order.listing is not None else None),
        crop_quality_grade=(
            order.crop_quality_grade
            or (order.listing.quality_grade if order.listing is not None else None)
        ),  # type: ignore[arg-type]
        crop_image_urls=crop_imgs,
        quantity=order.quantity,
        unit=order.unit,  # type: ignore[arg-type]
        agreed_price_per_unit=order.agreed_price_per_unit,
        total_amount=order.total_amount,
        status=order.status,  # type: ignore[arg-type]
        payment_status=order.payment_status,  # type: ignore[arg-type]
        delivery_address=order.delivery_address,
        delivery_district=order.delivery_district,
        delivery_state=order.delivery_state,
        logistics_notes=order.logistics_notes,
        inventory_deducted=order.inventory_deducted,
        inventory_restored=order.inventory_restored,
        cancellation_reason=order.cancellation_reason,
        cancelled_at=order.cancelled_at,
        confirmed_at=order.confirmed_at,
        completed_at=order.completed_at,
        can_cancel=order.status in CANCELLABLE_ORDER_STATUSES,
        is_demo=order.is_demo,
        created_at=order.created_at,
        updated_at=order.updated_at,
        farmer=farmer_summary,
        buyer=bid_service._build_public_buyer_summary(order.buyer),
        pool_id=order.pool_id,
        pool_title=pool_title,
        is_group_order=is_group,
        origin_districts=origin_districts,
        multi_origin_notice=multi_origin_notice,
        my_allocation=my_alloc_resp,
    )


def _to_order_detail(order: Order, current_user_id: UUID) -> OrderDetailResponse:
    summary = _to_order_summary(order, current_user_id=current_user_id)
    return OrderDetailResponse(
        **summary.model_dump(),
        history=[_to_history_response(h, current_user_id) for h in _ordered_history(order)],
    )


def _load_hydrated_order_or_404(db: Session, order_id: UUID) -> Order:
    order = db.scalar(
        select(Order)
        .options(
            joinedload(Order.listing),
            joinedload(Order.pool),
            joinedload(Order.allocations).joinedload(GroupOrderAllocation.farmer),
            joinedload(Order.farmer).joinedload(User.farmer_profile),
            joinedload(Order.buyer).joinedload(User.buyer_profile),
            joinedload(Order.history).joinedload(OrderHistory.actor),
        )
        .where(Order.id == order_id)
    )
    if order is None:
        raise AppException(
            detail="Order not found.",
            code="ORDER_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return order


def _lock_crop_and_order(db: Session, order_id: UUID) -> tuple[CropListing | None, Order]:
    """
    Acquire row locks in strict canonical hierarchy:
    group_pools (+ members) / crop_listings (when linked) -> orders (+ allocations).
    """
    meta = db.execute(
        select(Order.id, Order.listing_id, Order.pool_id).where(Order.id == order_id)
    ).first()
    if meta is None:
        raise AppException(
            detail="Order not found.",
            code="ORDER_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if meta.pool_id is not None:
        db.scalar(
            select(GroupPool)
            .where(GroupPool.id == meta.pool_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        db.scalars(
            select(GroupPoolMember)
            .where(GroupPoolMember.pool_id == meta.pool_id)
            .order_by(GroupPoolMember.id.asc())
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()

    crop: CropListing | None = None
    if meta.listing_id is not None:
        crop = crop_service.lock_crop_for_transaction(db, meta.listing_id)

    order = db.scalar(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if order is None:
        raise AppException(
            detail="Order not found.",
            code="ORDER_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if meta.pool_id is not None:
        db.scalars(
            select(GroupOrderAllocation)
            .where(GroupOrderAllocation.order_id == order.id)
            .order_by(GroupOrderAllocation.id.asc())
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()

    return crop, order


def convert_bid_to_order(
    db: Session,
    buyer: User,
    bid_id: UUID,
    payload: ConvertBidToOrderRequest | None = None,
) -> OrderDetailResponse:
    """
    Convert an accepted bid into an immutable commercial Order and deduct crop inventory.

    Locking order: crop_listings -> bids -> orders.
    Idempotent on retries once an order exists for `bid_id`.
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
            detail="Group pool bid conversion is not supported on listing orders.",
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

    if bid.buyer_id != buyer.id:
        raise AppException(
            detail="You do not have permission to convert another buyer's bid.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    # Idempotent retry guard: return existing order before failing on later crop stock depletion
    existing_order = db.scalar(
        select(Order)
        .where(Order.bid_id == bid.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if existing_order is not None:
        return _to_order_detail(
            _load_hydrated_order_or_404(db, existing_order.id), buyer.id
        )

    if bid.status != "accepted":
        raise AppException(
            detail=f"Only accepted bids can be converted into orders (current bid status: '{bid.status}').",
            code="BID_NOT_ACCEPTED",
            status_code=status.HTTP_409_CONFLICT,
        )

    if bid.listing_id != crop.id or bid.quantity_requested <= Decimal("0") or bid.offered_price_per_unit <= Decimal("0"):
        raise AppException(
            detail="Accepted bid state is invalid for order conversion.",
            code="INVALID_BID_FOR_ORDER",
            status_code=status.HTTP_409_CONFLICT,
        )

    bid_service._ensure_listing_eligible_for_bidding(crop)

    if bid.quantity_requested > crop.quantity:
        raise AppException(
            detail=(
                f"Insufficient available stock ({crop.quantity} {crop.unit}) "
                f"to fulfill accepted quantity ({bid.quantity_requested} {crop.unit})."
            ),
            code="INSUFFICIENT_LISTING_QUANTITY",
            status_code=status.HTTP_409_CONFLICT,
        )

    # Deduct agreed quantity atomically
    remaining = (crop.quantity - bid.quantity_requested).quantize(Decimal("0.001"))
    if remaining < Decimal("0"):
        raise AppException(
            detail="Insufficient crop inventory available.",
            code="INSUFFICIENT_LISTING_QUANTITY",
            status_code=status.HTTP_409_CONFLICT,
        )

    crop.quantity = remaining
    if crop.quantity == Decimal("0.000"):
        crop.status = "sold"

    delivery_address = (
        _clean_text(payload.delivery_address if payload else None)
        or _clean_text(buyer.address)
        or f"{buyer.district}, {buyer.state}"
    )
    delivery_district = (
        _clean_text(payload.delivery_district if payload else None) or buyer.district
    )
    delivery_state = (
        _clean_text(payload.delivery_state if payload else None) or buyer.state
    )
    logistics_notes = _clean_text(payload.logistics_notes if payload else None)

    agreed_total = (bid.quantity_requested * bid.offered_price_per_unit).quantize(
        Decimal("0.01")
    )
    order_number = _next_order_number(db)

    order = Order(
        order_number=order_number,
        buyer_id=buyer.id,
        farmer_id=crop.farmer_id,
        listing_id=crop.id,
        bid_id=bid.id,
        crop_name=crop.crop_name,
        crop_category=crop.category,
        crop_variety=crop.variety,
        crop_quality_grade=crop.quality_grade,
        quantity=bid.quantity_requested,
        unit=crop.unit,
        agreed_price_per_unit=bid.offered_price_per_unit,
        total_amount=agreed_total,
        delivery_address=delivery_address,
        delivery_district=delivery_district,
        delivery_state=delivery_state,
        logistics_notes=logistics_notes,
        status="placed",
        payment_status="pending",
        inventory_deducted=True,
        inventory_restored=False,
        is_demo=crop.is_demo,
    )
    db.add(crop)
    db.add(order)
    db.flush()

    db.add(
        OrderHistory(
            order_id=order.id,
            actor_id=buyer.id,
            actor_role="buyer",
            previous_status=None,
            new_status="placed",
            action="created",
            note=logistics_notes or f"Converted from accepted bid at ₹{bid.offered_price_per_unit}/{crop.unit}",
        )
    )

    notification_service.create_notification(
        db,
        user_id=crop.farmer_id,
        notif_type="order_placed",
        title=f"New order {order_number} placed",
        message=(
            f"{buyer.full_name} converted the accepted bid for {crop.crop_name} "
            f"({bid.quantity_requested} {crop.unit} at ₹{bid.offered_price_per_unit}/{crop.unit})."
        ),
        reference_type="order",
        reference_id=order.id,
    )

    db.commit()
    return _to_order_detail(_load_hydrated_order_or_404(db, order.id), buyer.id)


def list_buyer_orders(
    db: Session,
    buyer: User,
    status_filter: OrderStatus | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 12,
) -> PaginatedResponse[OrderSummaryResponse]:
    conditions = [Order.buyer_id == buyer.id]
    if status_filter:
        conditions.append(Order.status == status_filter)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                Order.order_number.ilike(pattern),
                Order.crop_name.ilike(pattern),
                Order.delivery_district.ilike(pattern),
                User.full_name.ilike(pattern),
            )
        )

    total = int(
        db.scalar(
            select(func.count(Order.id))
            .select_from(Order)
            .outerjoin(User, Order.farmer_id == User.id)
            .where(*conditions)
        )
        or 0
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    rows = db.scalars(
        select(Order)
        .outerjoin(User, Order.farmer_id == User.id)
        .options(
            joinedload(Order.listing),
            joinedload(Order.pool),
            selectinload(Order.allocations).joinedload(GroupOrderAllocation.farmer),
            joinedload(Order.farmer).joinedload(User.farmer_profile),
            joinedload(Order.buyer).joinedload(User.buyer_profile),
        )
        .where(*conditions)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse[OrderSummaryResponse](
        items=[_to_order_summary(row, current_user_id=buyer.id) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def list_farmer_orders(
    db: Session,
    farmer: User,
    status_filter: OrderStatus | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 12,
) -> PaginatedResponse[OrderSummaryResponse]:
    alloc_order_ids = select(GroupOrderAllocation.order_id).where(
        GroupOrderAllocation.farmer_id == farmer.id
    )
    creator_pool_ids = select(GroupPool.id).where(GroupPool.creator_id == farmer.id)
    conditions = [
        or_(
            Order.farmer_id == farmer.id,
            Order.id.in_(alloc_order_ids),
            Order.pool_id.in_(creator_pool_ids),
        )
    ]
    if status_filter:
        conditions.append(Order.status == status_filter)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                Order.order_number.ilike(pattern),
                Order.crop_name.ilike(pattern),
                Order.delivery_district.ilike(pattern),
                User.full_name.ilike(pattern),
                BuyerProfile.business_name.ilike(pattern),
            )
        )

    total = int(
        db.scalar(
            select(func.count(Order.id))
            .select_from(Order)
            .join(User, Order.buyer_id == User.id)
            .outerjoin(BuyerProfile, BuyerProfile.user_id == User.id)
            .where(*conditions)
        )
        or 0
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    rows = db.scalars(
        select(Order)
        .join(User, Order.buyer_id == User.id)
        .outerjoin(BuyerProfile, BuyerProfile.user_id == User.id)
        .options(
            joinedload(Order.listing),
            joinedload(Order.pool),
            selectinload(Order.allocations).joinedload(GroupOrderAllocation.farmer),
            joinedload(Order.farmer).joinedload(User.farmer_profile),
            joinedload(Order.buyer).joinedload(User.buyer_profile),
        )
        .where(*conditions)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse[OrderSummaryResponse](
        items=[_to_order_summary(row, current_user_id=farmer.id) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_buyer_order_detail(db: Session, buyer: User, order_id: UUID) -> OrderDetailResponse:
    order = _load_hydrated_order_or_404(db, order_id)
    if order.buyer_id != buyer.id:
        raise AppException(
            detail="You do not have permission to view another buyer's order.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return _to_order_detail(order, buyer.id)


def get_farmer_order_detail(db: Session, farmer: User, order_id: UUID) -> OrderDetailResponse:
    order = _load_hydrated_order_or_404(db, order_id)
    if not _farmer_has_order_access(order, farmer.id):
        raise AppException(
            detail="You do not have permission to view another farmer's order.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return _to_order_detail(order, farmer.id)


def get_order_history(
    db: Session, user: User, order_id: UUID
) -> list[OrderHistoryResponse]:
    order = _load_hydrated_order_or_404(db, order_id)
    if (
        order.buyer_id != user.id
        and not _farmer_has_order_access(order, user.id)
        and user.role != "admin"
    ):
        raise AppException(
            detail="You do not have permission to view this order's history.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return [_to_history_response(h, user.id) for h in _ordered_history(order)]


def _apply_farmer_status_transition(
    db: Session,
    farmer: User,
    order_id: UUID,
    next_status: FarmerNextOrderStatus,
    note: str | None = None,
) -> OrderDetailResponse:
    _crop, order = _lock_crop_and_order(db, order_id)
    if not _farmer_can_manage_order(order, farmer.id):
        raise AppException(
            detail="You do not have permission to modify another farmer's order.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if order.status in TERMINAL_ORDER_STATUSES:
        raise AppException(
            detail=f"Order is already in terminal status '{order.status}'.",
            code="INVALID_ORDER_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )

    allowed = FARMER_ORDER_TRANSITIONS.get(order.status, set())
    if next_status not in allowed:
        raise AppException(
            detail=f"Cannot transition order from '{order.status}' to '{next_status}'.",
            code="INVALID_ORDER_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )

    prev_status = order.status
    clean_note = _clean_text(note)
    order.status = next_status
    if next_status == "confirmed":
        order.confirmed_at = utc_now()

    db.add(order)
    db.add(
        OrderHistory(
            order_id=order.id,
            actor_id=farmer.id,
            actor_role="farmer",
            previous_status=prev_status,
            new_status=next_status,
            action=next_status,
            note=clean_note,
        )
    )

    notif_type = "order_confirmed" if next_status == "confirmed" else "order_status_updated"
    label = next_status.replace("_", " ").title()
    notification_service.create_notification(
        db,
        user_id=order.buyer_id,
        notif_type=notif_type,
        title=f"Order {order.order_number}: {label}",
        message=(
            f"{farmer.full_name} updated order {order.order_number} ({order.crop_name}) "
            f"to '{label}'."
        ),
        reference_type="order",
        reference_id=order.id,
    )

    db.commit()
    return _to_order_detail(_load_hydrated_order_or_404(db, order.id), farmer.id)


def confirm_order_by_farmer(
    db: Session,
    farmer: User,
    order_id: UUID,
    payload: OrderDecisionNoteRequest | None = None,
) -> OrderDetailResponse:
    return _apply_farmer_status_transition(
        db,
        farmer,
        order_id,
        "confirmed",
        note=payload.note if payload else None,
    )


def update_order_status_by_farmer(
    db: Session,
    farmer: User,
    order_id: UUID,
    next_status: FarmerNextOrderStatus,
    note: str | None = None,
) -> OrderDetailResponse:
    return _apply_farmer_status_transition(db, farmer, order_id, next_status, note=note)


def confirm_receipt_by_buyer(
    db: Session,
    buyer: User,
    order_id: UUID,
    payload: OrderDecisionNoteRequest | None = None,
) -> OrderDetailResponse:
    _crop, order = _lock_crop_and_order(db, order_id)
    if order.buyer_id != buyer.id:
        raise AppException(
            detail="You do not have permission to confirm receipt on another buyer's order.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if order.status != "delivered":
        raise AppException(
            detail=f"Receipt can only be confirmed when order is 'delivered' (current status: '{order.status}').",
            code="INVALID_ORDER_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )

    prev_status = order.status
    clean_note = _clean_text(payload.note if payload else None)
    order.status = "completed"
    order.completed_at = utc_now()

    db.add(order)
    db.add(
        OrderHistory(
            order_id=order.id,
            actor_id=buyer.id,
            actor_role="buyer",
            previous_status=prev_status,
            new_status="completed",
            action="completed",
            note=clean_note or "Buyer confirmed delivery receipt.",
        )
    )

    if order.farmer_id is not None:
        notification_service.create_notification(
            db,
            user_id=order.farmer_id,
            notif_type="order_completed",
            title=f"Order {order.order_number} completed",
            message=f"{buyer.full_name} confirmed receipt of {order.crop_name} ({order.quantity} {order.unit}).",
            reference_type="order",
            reference_id=order.id,
        )
    elif order.pool_id is not None:
        notified: set[UUID] = set()
        for alloc in (order.allocations or []):
            if alloc.farmer_id not in notified:
                notified.add(alloc.farmer_id)
                notification_service.create_notification(
                    db,
                    user_id=alloc.farmer_id,
                    notif_type="order_completed",
                    title=f"Collective order {order.order_number} completed",
                    message=f"{buyer.full_name} confirmed receipt of {order.crop_name} ({order.quantity} {order.unit}).",
                    reference_type="order",
                    reference_id=order.id,
                )
        pool = db.get(GroupPool, order.pool_id)
        if pool is not None:
            active_pool_orders = list(
                db.scalars(
                    select(Order).where(Order.pool_id == pool.id, Order.status != "cancelled")
                ).all()
            )
            if active_pool_orders and all(o.status == "completed" for o in active_pool_orders):
                pool.status = "completed"
                db.add(pool)

    db.commit()
    return _to_order_detail(_load_hydrated_order_or_404(db, order.id), buyer.id)


def cancel_order(
    db: Session,
    actor: User,
    order_id: UUID,
    payload: OrderCancelRequest | None = None,
    provider: "PaymentProvider | None" = None,
) -> OrderDetailResponse:
    """
    Cancel an eligible order and atomically restore deducted crop inventory once.

    Locking order: group_pools/crop_listings -> orders.
    Never restores inventory twice, and never reactivates archived/locked listings.
    """
    crop, order = _lock_crop_and_order(db, order_id)

    is_authorized = (
        (actor.role == "buyer" and order.buyer_id == actor.id)
        or (actor.role == "farmer" and _farmer_can_manage_order(order, actor.id))
    )
    if not is_authorized:
        raise AppException(
            detail="You do not have permission to cancel this order.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if order.status == "cancelled":
        raise AppException(
            detail="Order has already been cancelled.",
            code="ORDER_ALREADY_CANCELLED",
            status_code=status.HTTP_409_CONFLICT,
        )

    if order.status not in CANCELLABLE_ORDER_STATUSES:
        raise AppException(
            detail=(
                f"Order in status '{order.status}' has passed the fulfilment cancellation "
                "boundary (eligible only in placed, confirmed, or processing)."
            ),
            code="CANCELLATION_NOT_ALLOWED",
            status_code=status.HTTP_409_CONFLICT,
        )

    pool_allocs: list[GroupOrderAllocation] = []
    if order.pool_id is not None:
        pool_allocs = list(
            db.scalars(
                select(GroupOrderAllocation)
                .where(GroupOrderAllocation.order_id == order.id)
                .order_by(GroupOrderAllocation.id.asc())
            ).all()
        )
        if any(alloc.payout_status == "settled_manually" for alloc in pool_allocs):
            raise AppException(
                detail="Collective orders with manually settled farmer payouts cannot be cancelled.",
                code="SETTLED_ORDER_CANCELLATION_FORBIDDEN",
                status_code=status.HTTP_409_CONFLICT,
            )

    prev_status = order.status
    clean_reason = _clean_text(payload.reason if payload else None)

    if crop is not None and order.inventory_deducted and not order.inventory_restored:
        crop.quantity = (crop.quantity + order.quantity).quantize(Decimal("0.001"))
        # Only reactivate a listing that entered 'sold' due to stock depletion,
        # never reactivating manually archived, historically locked, draft, or expired listings.
        if crop.status == "sold" and crop.archive_reason is None:
            crop.status = "active"
        order.inventory_restored = True
        db.add(crop)
    elif order.pool_id is not None and not order.inventory_restored:
        pool = db.get(GroupPool, order.pool_id)
        if pool is not None:
            member_map = {
                m.id: m
                for m in db.scalars(
                    select(GroupPoolMember).where(GroupPoolMember.pool_id == pool.id)
                ).all()
            }
            for alloc in pool_allocs:
                if alloc.payout_status != "cancelled":
                    alloc.payout_status = "cancelled"
                    db.add(alloc)
                member = member_map.get(alloc.member_id)
                if member is not None:
                    member.allocated_quantity = max(
                        Decimal("0.000"),
                        (member.allocated_quantity - alloc.allocated_quantity).quantize(
                            Decimal("0.001")
                        ),
                    )
                    db.add(member)
            pool.allocated_quantity = max(
                Decimal("0.000"),
                (pool.allocated_quantity - order.quantity).quantize(Decimal("0.001")),
            )
            remaining_active_orders = db.scalar(
                select(func.count(Order.id)).where(
                    Order.pool_id == pool.id,
                    Order.id != order.id,
                    Order.status != "cancelled",
                )
            )
            if int(remaining_active_orders or 0) == 0 and pool.status in ("order_created", "bid_accepted", "sold", "bidding"):
                pool.status = "locked"
            elif (
                int(remaining_active_orders or 0) > 0
                and (pool.current_quantity - pool.allocated_quantity) > Decimal("0.000")
                and pool.status in ("order_created", "bid_accepted", "sold")
            ):
                pool.status = "bidding"
            db.add(pool)
        order.inventory_restored = True

    order.status = "cancelled"
    order.cancellation_reason = clean_reason
    order.cancelled_by_id = actor.id
    order.cancelled_at = utc_now()

    db.add(order)
    db.add(
        OrderHistory(
            order_id=order.id,
            actor_id=actor.id,
            actor_role=actor.role,  # type: ignore[arg-type]
            previous_status=prev_status,
            new_status="cancelled",
            action="cancelled",
            note=clean_reason,
        )
    )

    from app.services import logistics_service, payment_service

    payment_service.coordinate_paid_order_cancellation(
        db,
        actor=actor,
        order=order,
        reason=clean_reason,
        provider=provider,
    )
    logistics_service.cancel_active_delivery_with_order(
        db,
        order=order,
        actor=actor,
        reason=clean_reason,
    )

    recipient_id = order.farmer_id if actor.role == "buyer" else order.buyer_id
    if recipient_id is not None:
        notification_service.create_notification(
            db,
            user_id=recipient_id,
            notif_type="order_cancelled",
            title=f"Order {order.order_number} cancelled",
            message=(
                f"{actor.full_name} cancelled order {order.order_number} "
                f"({order.crop_name}, {order.quantity} {order.unit})."
            ),
            reference_type="order",
            reference_id=order.id,
        )
    elif order.pool_id is not None:
        notified_ids: set[UUID] = set()
        for alloc in (order.allocations or []):
            if alloc.farmer_id != actor.id and alloc.farmer_id not in notified_ids:
                notified_ids.add(alloc.farmer_id)
                notification_service.create_notification(
                    db,
                    user_id=alloc.farmer_id,
                    notif_type="order_cancelled",
                    title=f"Collective order {order.order_number} cancelled",
                    message=(
                        f"{actor.full_name} cancelled order {order.order_number} "
                        f"({order.crop_name}); pool allocation released."
                    ),
                    reference_type="order",
                    reference_id=order.id,
                )

    db.commit()
    return _to_order_detail(_load_hydrated_order_or_404(db, order.id), actor.id)
