from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
import math
from typing import Iterable
from uuid import UUID

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.exceptions import AppException
from app.db.base import utc_now
from app.models.bid import Bid
from app.models.crop import CropListing
from app.models.order import Order, OrderHistory
from app.models.pool import GroupOrderAllocation, GroupPool, GroupPoolMember
from app.models.user import BuyerProfile, FarmerProfile, User
from app.schemas.common import PaginatedResponse
from app.schemas.pool import (
    AllocationPayoutStatus,
    AllocationSettleRequest,
    GroupOrderAllocationResponse,
    GroupPoolDetailResponse,
    GroupPoolSummaryResponse,
    PoolAcceptBidRequest,
    PoolActionNoteRequest,
    PoolBidItemResponse,
    PoolCreateRequest,
    PoolJoinRequest,
    PoolLinkedOrderSummary,
    PoolModerationRequest,
    PoolModerationStatus,
    PoolPlaceBidRequest,
    PoolSortBy,
    PoolStatus,
    PoolUpdateBidRequest,
    PoolWithdrawRequest,
    PublicPoolMemberItem,
)
from app.services import (
    audit_service,
    bid_service,
    crop_service,
    notification_service,
)

JOINABLE_POOL_STATUSES = {"open", "target_reached"}
WITHDRAWABLE_POOL_STATUSES = {"open", "target_reached"}
LOCKABLE_POOL_STATUSES = {"open", "target_reached"}
BID_OPENABLE_POOL_STATUSES = {"open", "target_reached", "locked"}
BIDDABLE_POOL_STATUSES = {"target_reached", "locked", "bidding"}
CANCELLABLE_POOL_STATUSES = {"draft", "open", "target_reached", "locked", "bidding", "expired"}
ACTIVE_MEMBER_STATUSES = ("joined", "confirmed")
BUYER_DISCOVERY_DEFAULT_STATUSES = ("open", "target_reached", "locked", "bidding")


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _q3(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass
class ComputedAllocationShare:
    member: GroupPoolMember
    allocated_quantity: Decimal
    allocated_share_percentage: Decimal
    allocated_amount: Decimal


def compute_pro_rata_allocations(
    members: Iterable[GroupPoolMember],
    *,
    quantity_to_allocate: Decimal,
    agreed_price_per_unit: Decimal,
) -> list[ComputedAllocationShare]:
    """
    Deterministic largest-remainder pro-rata allocation for pooled produce.

    Guarantees:
    - Each allocation uses remaining unallocated capacity (contributed - allocated).
    - Sum of `allocated_quantity` equals `quantity_to_allocate` to exact `0.001` unit precision.
    - Sum of `allocated_amount` equals exact `ROUND_HALF_UP` INR total to `0.01` paise precision.
    - Tie-breaking order is strictly deterministic: descending remainder, then earliest
      `joined_at`, then ascending string member UUID.
    """
    q_target = quantity_to_allocate.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    price = agreed_price_per_unit.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if q_target <= Decimal("0.000") or price <= Decimal("0.00"):
        raise ValueError("Allocation quantity and price must be strictly positive.")

    ordered_members = sorted(
        [
            m
            for m in members
            if m.status in ACTIVE_MEMBER_STATUSES
            and (m.contributed_quantity - m.allocated_quantity) > Decimal("0.000")
        ],
        key=lambda m: (_as_utc(m.joined_at) or utc_now(), str(m.id)),
    )
    if not ordered_members:
        raise ValueError("No eligible pool members with remaining unallocated quantity.")

    remaining_map: dict[UUID, Decimal] = {
        m.id: (m.contributed_quantity - m.allocated_quantity).quantize(Decimal("0.001"))
        for m in ordered_members
    }
    total_available = sum(remaining_map.values(), Decimal("0.000"))
    if total_available < q_target:
        raise ValueError(
            f"Pool remaining unallocated quantity ({total_available}) is less than order quantity ({q_target})."
        )

    # Step 1: Allocate quantities (0.001 unit precision)
    qty_entries: list[dict[str, object]] = []
    for idx, m in enumerate(ordered_members):
        avail = remaining_map[m.id]
        exact_q = (q_target * avail) / total_available
        floor_q = exact_q.quantize(Decimal("0.001"), rounding=ROUND_DOWN)
        if floor_q > avail:
            floor_q = avail
        qty_entries.append(
            {
                "member": m,
                "idx": idx,
                "avail": avail,
                "qty": floor_q,
                "rem": exact_q - floor_q,
            }
        )

    qty_sum = sum((entry["qty"] for entry in qty_entries), Decimal("0.000"))  # type: ignore[arg-type]
    qty_steps_left = int(((q_target - qty_sum) * Decimal("1000")).to_integral_value(rounding=ROUND_HALF_UP))
    step_qty = Decimal("0.001")

    if qty_steps_left > 0:
        ranked = sorted(
            qty_entries,
            key=lambda e: (
                -(e["rem"]),  # type: ignore[operator]
                _as_utc(e["member"].joined_at) or utc_now(),  # type: ignore[attr-defined]
                str(e["member"].id),  # type: ignore[attr-defined]
            ),
        )
        while qty_steps_left > 0:
            progressed = False
            for entry in ranked:
                if qty_steps_left == 0:
                    break
                cur_q: Decimal = entry["qty"]  # type: ignore[assignment]
                avail_q: Decimal = entry["avail"]  # type: ignore[assignment]
                if cur_q + step_qty <= avail_q:
                    entry["qty"] = cur_q + step_qty
                    qty_steps_left -= 1
                    progressed = True
            if not progressed:
                raise ValueError("Unable to distribute remaining quantity steps within member caps.")

    participating = [
        entry
        for entry in qty_entries
        if entry["qty"] > Decimal("0.000")  # type: ignore[operator]
    ]
    final_qty_sum = sum((entry["qty"] for entry in participating), Decimal("0.000"))  # type: ignore[arg-type]
    assert final_qty_sum == q_target, f"Quantity invariant violated: {final_qty_sum} != {q_target}"

    # Step 2: Allocate INR monetary amounts (0.01 precision) strictly summing to order_total
    order_total = (q_target * price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    money_entries: list[dict[str, object]] = []
    for entry in participating:
        m: GroupPoolMember = entry["member"]  # type: ignore[assignment]
        alloc_q: Decimal = entry["qty"]  # type: ignore[assignment]
        exact_amt = (order_total * alloc_q) / q_target
        floor_amt = exact_amt.quantize(Decimal("0.01"), rounding=ROUND_DOWN)
        share_pct = ((alloc_q / q_target) * Decimal("100")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        money_entries.append(
            {
                "member": m,
                "qty": alloc_q,
                "share_pct": share_pct,
                "amt": floor_amt,
                "rem": exact_amt - floor_amt,
            }
        )

    amt_sum = sum((entry["amt"] for entry in money_entries), Decimal("0.00"))  # type: ignore[arg-type]
    paise_left = int(((order_total - amt_sum) * Decimal("100")).to_integral_value(rounding=ROUND_HALF_UP))
    step_amt = Decimal("0.01")

    if paise_left > 0:
        ranked_money = sorted(
            money_entries,
            key=lambda e: (
                -(e["rem"]),  # type: ignore[operator]
                _as_utc(e["member"].joined_at) or utc_now(),  # type: ignore[attr-defined]
                str(e["member"].id),  # type: ignore[attr-defined]
            ),
        )
        idx = 0
        while paise_left > 0:
            target_entry = ranked_money[idx % len(ranked_money)]
            target_entry["amt"] = target_entry["amt"] + step_amt  # type: ignore[operator]
            paise_left -= 1
            idx += 1

    final_amt_sum = sum((entry["amt"] for entry in money_entries), Decimal("0.00"))  # type: ignore[arg-type]
    assert final_amt_sum == order_total, f"Monetary invariant violated: {final_amt_sum} != {order_total}"

    for entry in money_entries:
        if entry["amt"] <= Decimal("0.00"):  # type: ignore[operator]
            raise ValueError(
                "Allocation rounding produces a ₹0.00 monetary share for a participating farmer, "
                "which cannot be represented without breaking financial conservation."
            )

    return [
        ComputedAllocationShare(
            member=entry["member"],  # type: ignore[arg-type]
            allocated_quantity=entry["qty"],  # type: ignore[arg-type]
            allocated_share_percentage=entry["share_pct"],  # type: ignore[arg-type]
            allocated_amount=entry["amt"],  # type: ignore[arg-type]
        )
        for entry in money_entries
    ]


def _recompute_pool_quantities_and_shares(pool: GroupPool, active_members: list[GroupPoolMember]) -> None:
    total_qty = sum((m.contributed_quantity for m in active_members), Decimal("0.000")).quantize(
        Decimal("0.001"), rounding=ROUND_HALF_UP
    )
    total_alloc = sum((m.allocated_quantity for m in active_members), Decimal("0.000")).quantize(
        Decimal("0.001"), rounding=ROUND_HALF_UP
    )
    pool.current_quantity = total_qty
    pool.allocated_quantity = total_alloc

    for member in active_members:
        if total_qty > Decimal("0.000"):
            member.share_percentage = (
                (member.contributed_quantity / total_qty) * Decimal("100")
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:
            member.share_percentage = Decimal("0.00")


def _lock_pool_hierarchy(
    db: Session,
    pool_id: UUID,
    *,
    lock_members: bool = True,
    lock_crops: bool = False,
    lock_bids: bool = False,
) -> tuple[GroupPool, list[GroupPoolMember], list[CropListing], list[Bid]]:
    """
    Canonical lock acquisition hierarchy for Group Selling concurrency safety:
    1. GroupPool (FOR UPDATE)
    2. GroupPoolMember ordered by id ASC (FOR UPDATE)
    3. CropListing ordered by id ASC (FOR UPDATE)
    4. Bid ordered by id ASC (FOR UPDATE)
    """
    pool = db.scalar(
        select(GroupPool)
        .where(GroupPool.id == pool_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if pool is None:
        raise AppException(
            detail="Group pool not found.",
            code="POOL_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    members: list[GroupPoolMember] = []
    if lock_members:
        members = list(
            db.scalars(
                select(GroupPoolMember)
                .where(GroupPoolMember.pool_id == pool.id)
                .order_by(GroupPoolMember.id.asc())
                .with_for_update()
                .execution_options(populate_existing=True)
            ).all()
        )

    crops: list[CropListing] = []
    if lock_crops and members:
        listing_ids = sorted(
            {
                m.crop_listing_id
                for m in members
                if m.crop_listing_id is not None and m.status in ACTIVE_MEMBER_STATUSES
            },
            key=str,
        )
        for lid in listing_ids:
            crops.append(crop_service.lock_crop_for_transaction(db, lid))

    bids: list[Bid] = []
    if lock_bids:
        bids = list(
            db.scalars(
                select(Bid)
                .where(Bid.pool_id == pool.id)
                .order_by(Bid.id.asc())
                .with_for_update()
                .execution_options(populate_existing=True)
            ).all()
        )

    return pool, members, crops, bids


def _load_hydrated_pool_or_404(db: Session, pool_id: UUID) -> GroupPool:
    pool = db.scalar(
        select(GroupPool)
        .options(
            joinedload(GroupPool.creator),
            joinedload(GroupPool.members).joinedload(GroupPoolMember.farmer).joinedload(User.farmer_profile),
            joinedload(GroupPool.bids).joinedload(Bid.buyer).joinedload(User.buyer_profile),
            joinedload(GroupPool.bids).joinedload(Bid.order),
            joinedload(GroupPool.orders),
            joinedload(GroupPool.allocations).joinedload(GroupOrderAllocation.farmer),
            joinedload(GroupPool.allocations).joinedload(GroupOrderAllocation.order),
        )
        .where(GroupPool.id == pool_id)
    )
    if pool is None:
        raise AppException(
            detail="Group pool not found.",
            code="POOL_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return pool


def _build_pool_summary(
    pool: GroupPool, viewer: User | None
) -> GroupPoolSummaryResponse:
    active_members = [
        m for m in (pool.members or []) if m.status in ACTIVE_MEMBER_STATUSES
    ]
    active_bids = [
        b for b in (pool.bids or []) if b.status in ("pending", "countered")
    ]
    orders = list(pool.orders or [])
    remaining_cap = max(
        Decimal("0.000"),
        (pool.target_quantity - pool.current_quantity).quantize(Decimal("0.001")),
    )
    avail_for_order = max(
        Decimal("0.000"),
        (pool.current_quantity - pool.allocated_quantity).quantize(Decimal("0.001")),
    )
    if pool.target_quantity > Decimal("0.000"):
        fill_pct = min(
            Decimal("100.00"),
            ((pool.current_quantity / pool.target_quantity) * Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            ),
        )
    else:
        fill_pct = Decimal("0.00")

    viewer_is_creator = bool(viewer is not None and pool.creator_id == viewer.id)
    viewer_member = (
        next((m for m in active_members if m.farmer_id == viewer.id), None)
        if viewer is not None
        else None
    )

    return GroupPoolSummaryResponse(
        id=pool.id,
        creator_id=pool.creator_id,
        creator_name=pool.creator.full_name if pool.creator else "Farmer Organizer",
        title=pool.title,
        description=pool.description,
        crop_name=pool.crop_name,
        category=pool.category,
        variety=pool.variety,
        quality_grade=pool.quality_grade,  # type: ignore[arg-type]
        target_quantity=pool.target_quantity,
        current_quantity=pool.current_quantity,
        allocated_quantity=pool.allocated_quantity,
        remaining_capacity=remaining_cap,
        available_for_order=avail_for_order,
        fill_percentage=fill_pct,
        unit=pool.unit,  # type: ignore[arg-type]
        target_price_per_unit=pool.target_price_per_unit,
        state=pool.state,
        district=pool.district,
        status=pool.status,  # type: ignore[arg-type]
        moderation_status=pool.moderation_status,  # type: ignore[arg-type]
        moderation_reason=(
            pool.moderation_reason
            if viewer is not None and (viewer.role == "admin" or viewer_is_creator)
            else None
        ),
        deadline_at=pool.deadline_at,
        member_count=len(active_members),
        active_bids_count=len(active_bids),
        order_count=len(orders),
        viewer_is_creator=viewer_is_creator,
        viewer_is_member=viewer_member is not None,
        viewer_contributed_quantity=(
            viewer_member.contributed_quantity if viewer_member is not None else Decimal("0.000")
        ),
        is_demo=pool.is_demo,
        created_at=pool.created_at,
        updated_at=pool.updated_at,
    )


def _build_allocation_response(
    alloc: GroupOrderAllocation,
    *,
    pool_title: str | None = None,
) -> GroupOrderAllocationResponse:
    farmer = alloc.farmer
    order = alloc.order
    pool = alloc.pool
    crop_name = (
        order.crop_name
        if order is not None
        else (pool.crop_name if pool is not None else "Pooled Crop")
    )
    unit = (
        order.unit
        if order is not None
        else (pool.unit if pool is not None else "quintal")
    )
    return GroupOrderAllocationResponse(
        id=alloc.id,
        order_id=alloc.order_id,
        order_number=order.order_number if order is not None else None,
        order_status=order.status if order is not None else None,
        pool_id=alloc.pool_id,
        pool_title=pool_title or (pool.title if pool is not None else None),
        member_id=alloc.member_id,
        farmer_id=alloc.farmer_id,
        farmer_name=farmer.full_name if farmer is not None else "Participating Farmer",
        farmer_district=farmer.district if farmer is not None else "",
        farmer_state=farmer.state if farmer is not None else "",
        crop_listing_id=alloc.crop_listing_id,
        crop_name=crop_name,
        unit=unit,  # type: ignore[arg-type]
        contributed_quantity_snapshot=alloc.contributed_quantity_snapshot,
        allocated_quantity=alloc.allocated_quantity,
        allocation_share_percentage=alloc.allocation_share_percentage,
        agreed_price_per_unit=alloc.agreed_price_per_unit,
        allocated_amount=alloc.allocated_amount,
        buyer_payment_status=order.payment_status if order is not None else None,
        payout_status=alloc.payout_status,  # type: ignore[arg-type]
        settlement_reference=alloc.settlement_reference,
        settled_at=alloc.settled_at,
        pickup_state=alloc.pickup_state,
        pickup_district=alloc.pickup_district,
        pickup_location_note=alloc.pickup_location_note,
        created_at=alloc.created_at,
        updated_at=alloc.updated_at,
    )


def _build_pool_detail(
    pool: GroupPool, viewer: User | None
) -> GroupPoolDetailResponse:
    summary = _build_pool_summary(pool, viewer)
    is_admin = viewer is not None and viewer.role == "admin"
    is_creator = summary.viewer_is_creator
    is_active_member = summary.viewer_is_member

    ordered_members = sorted(
        list(pool.members or []),
        key=lambda m: (_as_utc(m.joined_at) or utc_now(), str(m.id)),
    )
    member_items: list[PublicPoolMemberItem] = []
    origin_districts_set: set[str] = set()
    for m in ordered_members:
        if m.status == "withdrawn" and not (
            is_admin or is_creator or (viewer is not None and m.farmer_id == viewer.id)
        ):
            continue
        is_self = viewer is not None and m.farmer_id == viewer.id
        farmer = m.farmer
        if m.status in ACTIVE_MEMBER_STATUSES and farmer is not None:
            origin_districts_set.add(f"{farmer.district}, {farmer.state}")
        member_items.append(
            PublicPoolMemberItem(
                id=m.id,
                pool_id=m.pool_id,
                farmer_id=m.farmer_id if (is_self or is_admin) else None,
                listing_id=m.crop_listing_id if (is_self or is_admin) else None,
                farmer_display_name=farmer.full_name if farmer else "Verified Farmer",
                village_or_city=farmer.village_or_city if farmer else None,
                district=farmer.district if farmer else pool.district,
                state=farmer.state if farmer else pool.state,
                verification_status=farmer.verification_status if farmer else "pending",
                contributed_quantity=m.contributed_quantity,
                allocated_quantity=m.allocated_quantity,
                share_percentage=m.share_percentage,
                status=m.status,  # type: ignore[arg-type]
                joined_at=m.joined_at,
                withdrawn_at=m.withdrawn_at if (is_self or is_admin or is_creator) else None,
                withdrawal_reason=m.withdrawal_reason if (is_self or is_admin) else None,
                is_self=is_self,
            )
        )

    bid_items: list[PoolBidItemResponse] = []
    ordered_bids = sorted(
        list(pool.bids or []),
        key=lambda b: (_as_utc(b.created_at) or utc_now(), str(b.id)),
        reverse=True,
    )
    for b in ordered_bids:
        is_own_bid = viewer is not None and b.buyer_id == viewer.id
        can_see_bid = is_admin or is_creator or is_active_member or is_own_bid
        if not can_see_bid:
            continue
        bid_items.append(
            PoolBidItemResponse(
                id=b.id,
                pool_id=b.pool_id or pool.id,
                status=b.status,
                offered_price_per_unit=b.offered_price_per_unit,
                quantity_requested=b.quantity_requested,
                total_amount=b.total_amount,
                message=b.message,
                buyer=bid_service._build_public_buyer_summary(b.buyer),
                is_own_bid=is_own_bid,
                order_id=b.order.id if b.order is not None else None,
                order_number=b.order.order_number if b.order is not None else None,
                expires_at=b.expires_at,
                created_at=b.created_at,
                updated_at=b.updated_at,
            )
        )

    origin_districts = sorted(origin_districts_set)
    order_items: list[PoolLinkedOrderSummary] = []
    ordered_orders = sorted(
        list(pool.orders or []),
        key=lambda o: (_as_utc(o.created_at) or utc_now(), str(o.id)),
        reverse=True,
    )
    for o in ordered_orders:
        is_order_buyer = viewer is not None and o.buyer_id == viewer.id
        if is_admin or is_creator or is_active_member or is_order_buyer:
            order_items.append(
                PoolLinkedOrderSummary(
                    id=o.id,
                    order_number=o.order_number,
                    bid_id=o.bid_id,
                    quantity=o.quantity,
                    unit=o.unit,  # type: ignore[arg-type]
                    agreed_price_per_unit=o.agreed_price_per_unit,
                    total_amount=o.total_amount,
                    status=o.status,
                    payment_status=o.payment_status,
                    delivery_district=o.delivery_district,
                    delivery_state=o.delivery_state,
                    origin_districts=origin_districts,
                    created_at=o.created_at,
                )
            )

    alloc_items: list[GroupOrderAllocationResponse] = []
    ordered_allocs = sorted(
        list(pool.allocations or []),
        key=lambda a: (_as_utc(a.created_at) or utc_now(), str(a.id)),
    )
    for a in ordered_allocs:
        if is_admin or (viewer is not None and a.farmer_id == viewer.id):
            alloc_items.append(_build_allocation_response(a, pool_title=pool.title))

    return GroupPoolDetailResponse(
        **summary.model_dump(),
        members=member_items,
        bids=bid_items,
        orders=order_items,
        allocations=alloc_items,
        multi_origin_districts=origin_districts,
    )


def create_pool(
    db: Session,
    *,
    creator: User,
    payload: PoolCreateRequest,
) -> GroupPoolDetailResponse:
    pool = GroupPool(
        creator_id=creator.id,
        title=payload.title,
        description=payload.description,
        crop_name=payload.crop_name,
        category=payload.category,
        variety=payload.variety,
        quality_grade=payload.quality_grade,
        target_quantity=_q3(payload.target_quantity),
        current_quantity=Decimal("0.000"),
        allocated_quantity=Decimal("0.000"),
        unit=payload.unit,
        target_price_per_unit=_q2(payload.target_price_per_unit),
        state=payload.state,
        district=payload.district,
        status=payload.initial_status,
        moderation_status="clear",
        deadline_at=payload.deadline_at,
        is_demo=False,
    )
    db.add(pool)
    db.flush()

    if payload.initial_listing_id is not None:
        if payload.initial_contribution_quantity is None:
            raise AppException(
                detail="Initial contribution quantity is required when specifying a listing.",
                code="CONTRIBUTION_QUANTITY_REQUIRED",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        if pool.status == "draft":
            pool.status = "open"
        _apply_pool_join(
            db,
            pool_id=pool.id,
            farmer=creator,
            listing_id=payload.initial_listing_id,
            contributed_quantity=payload.initial_contribution_quantity,
        )

    db.commit()
    return _build_pool_detail(_load_hydrated_pool_or_404(db, pool.id), creator)


def list_pools(
    db: Session,
    *,
    viewer: User | None = None,
    search: str | None = None,
    crop_name: str | None = None,
    category: str | None = None,
    state: str | None = None,
    district: str | None = None,
    status_filter: PoolStatus | None = None,
    open_for_bids: bool = False,
    sort_by: PoolSortBy = "newest",
    page: int = 1,
    page_size: int = 12,
) -> PaginatedResponse[GroupPoolSummaryResponse]:
    conditions = [
        GroupPool.moderation_status == "clear",
        GroupPool.status != "draft",
        User.is_active.is_(True),
    ]
    if open_for_bids:
        conditions.append(GroupPool.status.in_(BIDDABLE_POOL_STATUSES))
        conditions.append(GroupPool.current_quantity > GroupPool.allocated_quantity)
    elif status_filter:
        conditions.append(GroupPool.status == status_filter)
    else:
        conditions.append(GroupPool.status.in_(("open", "target_reached", "locked", "bidding", "order_created", "completed")))

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                GroupPool.title.ilike(pattern),
                GroupPool.crop_name.ilike(pattern),
                GroupPool.variety.ilike(pattern),
                GroupPool.district.ilike(pattern),
                GroupPool.state.ilike(pattern),
            )
        )
    if crop_name and crop_name.strip():
        conditions.append(GroupPool.crop_name.ilike(f"%{crop_name.strip()}%"))
    if category and category.strip():
        conditions.append(GroupPool.category.ilike(category.strip()))
    if state and state.strip():
        conditions.append(GroupPool.state.ilike(state.strip()))
    if district and district.strip():
        conditions.append(GroupPool.district.ilike(f"%{district.strip()}%"))

    total = int(
        db.scalar(
            select(func.count(GroupPool.id))
            .select_from(GroupPool)
            .join(User, GroupPool.creator_id == User.id)
            .where(*conditions)
        )
        or 0
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    order_clauses = {
        "newest": (GroupPool.created_at.desc(), GroupPool.id.desc()),
        "target_desc": (GroupPool.target_quantity.desc(), GroupPool.created_at.desc(), GroupPool.id.desc()),
        "fill_desc": (GroupPool.current_quantity.desc(), GroupPool.created_at.desc(), GroupPool.id.desc()),
        "deadline_asc": (GroupPool.deadline_at.asc(), GroupPool.id.asc()),
        "price_asc": (GroupPool.target_price_per_unit.asc(), GroupPool.created_at.desc(), GroupPool.id.desc()),
    }[sort_by]

    rows = (
        db.scalars(
            select(GroupPool)
            .join(User, GroupPool.creator_id == User.id)
            .options(
                joinedload(GroupPool.creator),
                selectinload(GroupPool.members),
                selectinload(GroupPool.bids),
                selectinload(GroupPool.orders),
            )
            .where(*conditions)
            .order_by(*order_clauses)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .all()
    )

    return PaginatedResponse[GroupPoolSummaryResponse](
        items=[_build_pool_summary(row, viewer) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def list_my_pools(
    db: Session,
    *,
    farmer: User,
    status_filter: PoolStatus | None = None,
    page: int = 1,
    page_size: int = 12,
) -> PaginatedResponse[GroupPoolSummaryResponse]:
    member_pool_ids = select(GroupPoolMember.pool_id).where(
        GroupPoolMember.farmer_id == farmer.id,
        GroupPoolMember.status.in_(ACTIVE_MEMBER_STATUSES),
    )
    conditions = [
        or_(
            GroupPool.creator_id == farmer.id,
            GroupPool.id.in_(member_pool_ids),
        )
    ]
    if status_filter:
        conditions.append(GroupPool.status == status_filter)

    total = int(
        db.scalar(select(func.count(GroupPool.id)).where(*conditions)) or 0
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    rows = (
        db.scalars(
            select(GroupPool)
            .options(
                joinedload(GroupPool.creator),
                selectinload(GroupPool.members),
                selectinload(GroupPool.bids),
                selectinload(GroupPool.orders),
            )
            .where(*conditions)
            .order_by(GroupPool.updated_at.desc(), GroupPool.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .all()
    )

    return PaginatedResponse[GroupPoolSummaryResponse](
        items=[_build_pool_summary(row, farmer) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_pool_detail(
    db: Session,
    *,
    pool_id: UUID,
    viewer: User | None = None,
) -> GroupPoolDetailResponse:
    pool = _load_hydrated_pool_or_404(db, pool_id)
    is_admin = viewer is not None and viewer.role == "admin"
    is_creator = viewer is not None and pool.creator_id == viewer.id
    is_member = viewer is not None and any(
        m.farmer_id == viewer.id and m.status in ACTIVE_MEMBER_STATUSES
        for m in (pool.members or [])
    )
    if (pool.moderation_status != "clear" or pool.status == "draft") and not (
        is_admin or is_creator or is_member
    ):
        raise AppException(
            detail="Group pool not found.",
            code="POOL_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return _build_pool_detail(pool, viewer)


def _apply_pool_join(
    db: Session,
    *,
    pool_id: UUID,
    farmer: User,
    listing_id: UUID,
    contributed_quantity: Decimal,
) -> GroupPoolMember:
    pool, members, _, _ = _lock_pool_hierarchy(db, pool_id, lock_members=True)
    if pool.moderation_status != "clear":
        raise AppException(
            detail="This pool is currently unavailable for contributions due to moderation review.",
            code="POOL_MODERATED",
            status_code=status.HTTP_409_CONFLICT,
        )
    if pool.status not in JOINABLE_POOL_STATUSES:
        raise AppException(
            detail=f"Cannot join pool in status '{pool.status}'.",
            code="POOL_NOT_OPEN_FOR_JOIN",
            status_code=status.HTTP_409_CONFLICT,
        )
    exp = _as_utc(pool.deadline_at)
    if exp is not None and exp <= utc_now():
        raise AppException(
            detail="This pool's contribution deadline has passed.",
            code="POOL_EXPIRED",
            status_code=status.HTTP_409_CONFLICT,
        )

    active_members = [m for m in members if m.status in ACTIVE_MEMBER_STATUSES]
    if any(m.farmer_id == farmer.id for m in active_members):
        raise AppException(
            detail="You already have an active contribution in this pool.",
            code="ALREADY_POOL_MEMBER",
            status_code=status.HTTP_409_CONFLICT,
        )

    crop = crop_service.lock_crop_for_transaction(db, listing_id)
    if crop.farmer_id != farmer.id:
        raise AppException(
            detail="You can only contribute your own crop listings to a group pool.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if crop.status != "active":
        raise AppException(
            detail=f"Only active crop listings can join a pool (current status: '{crop.status}').",
            code="CROP_NOT_ACTIVE",
            status_code=status.HTTP_409_CONFLICT,
        )
    if crop.moderation_status != "clear":
        raise AppException(
            detail="Crop listing is not eligible because it is under moderation review.",
            code="CROP_NOT_ELIGIBLE",
            status_code=status.HTTP_409_CONFLICT,
        )
    if crop.crop_name.strip().lower() != pool.crop_name.strip().lower():
        raise AppException(
            detail=f"Listing crop '{crop.crop_name}' does not match pool crop '{pool.crop_name}'.",
            code="CROP_POOL_MISMATCH",
            status_code=status.HTTP_409_CONFLICT,
        )
    if crop.unit != pool.unit:
        raise AppException(
            detail=f"Listing unit '{crop.unit}' does not match pool unit '{pool.unit}'.",
            code="UNIT_MISMATCH",
            status_code=status.HTTP_409_CONFLICT,
        )
    if crop.quality_grade != pool.quality_grade:
        raise AppException(
            detail=f"Listing quality grade '{crop.quality_grade}' does not match pool requirement '{pool.quality_grade}'.",
            code="QUALITY_GRADE_MISMATCH",
            status_code=status.HTTP_409_CONFLICT,
        )
    if (
        pool.variety
        and crop.variety
        and pool.variety.strip().lower() != crop.variety.strip().lower()
    ):
        raise AppException(
            detail=f"Listing variety '{crop.variety}' does not match pool variety '{pool.variety}'.",
            code="VARIETY_MISMATCH",
            status_code=status.HTTP_409_CONFLICT,
        )

    qty = _q3(contributed_quantity)
    if qty <= Decimal("0.000"):
        raise AppException(
            detail="Contribution quantity must be greater than zero.",
            code="INVALID_QUANTITY",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    if qty > crop.quantity:
        raise AppException(
            detail=f"Requested contribution ({qty} {pool.unit}) exceeds listing available quantity ({crop.quantity} {crop.unit}).",
            code="INSUFFICIENT_LISTING_QUANTITY",
            status_code=status.HTTP_409_CONFLICT,
        )
    if pool.current_quantity + qty > pool.target_quantity:
        remaining = (pool.target_quantity - pool.current_quantity).quantize(Decimal("0.001"))
        raise AppException(
            detail=f"Contribution exceeds pool remaining capacity ({remaining} {pool.unit}).",
            code="POOL_CAPACITY_EXCEEDED",
            status_code=status.HTTP_409_CONFLICT,
        )

    # Atomically deduct inventory from farmer's CropListing
    crop.quantity = (crop.quantity - qty).quantize(Decimal("0.001"))
    if crop.quantity == Decimal("0.000"):
        crop.status = "in_pool"

    member = GroupPoolMember(
        pool_id=pool.id,
        farmer_id=farmer.id,
        crop_listing_id=crop.id,
        contributed_quantity=qty,
        allocated_quantity=Decimal("0.000"),
        share_percentage=Decimal("0.00"),
        status="joined",
    )
    db.add(crop)
    try:
        with db.begin_nested():
            db.add(member)
            db.flush()
    except IntegrityError as exc:
        raise AppException(
            detail="You already have an active contribution in this pool.",
            code="ALREADY_POOL_MEMBER",
            status_code=status.HTTP_409_CONFLICT,
        ) from exc

    updated_active = active_members + [member]
    _recompute_pool_quantities_and_shares(pool, updated_active)
    if pool.current_quantity >= pool.target_quantity:
        pool.status = "target_reached"

    db.add(pool)
    for m in updated_active:
        db.add(m)

    if farmer.id != pool.creator_id:
        notification_service.create_notification(
            db,
            user_id=pool.creator_id,
            notif_type="pool_member_joined",
            title=f"New contribution in {pool.title}",
            message=f"{farmer.full_name} contributed {qty} {pool.unit} of {pool.crop_name} to your selling pool.",
            reference_type="pool",
            reference_id=pool.id,
        )
    return member


def join_pool(
    db: Session,
    *,
    pool_id: UUID,
    farmer: User,
    payload: PoolJoinRequest,
) -> GroupPoolDetailResponse:
    _apply_pool_join(
        db,
        pool_id=pool_id,
        farmer=farmer,
        listing_id=payload.listing_id,
        contributed_quantity=payload.contributed_quantity,
    )
    db.commit()
    return _build_pool_detail(_load_hydrated_pool_or_404(db, pool_id), farmer)


def withdraw_from_pool(
    db: Session,
    *,
    pool_id: UUID,
    farmer: User,
    payload: PoolWithdrawRequest | None = None,
) -> GroupPoolDetailResponse:
    pool, members, _, bids = _lock_pool_hierarchy(
        db, pool_id, lock_members=True, lock_bids=True
    )
    if pool.status not in WITHDRAWABLE_POOL_STATUSES:
        raise AppException(
            detail=f"Cannot withdraw from pool after it has entered '{pool.status}' status.",
            code="POOL_LOCKED_FOR_WITHDRAWAL",
            status_code=status.HTTP_409_CONFLICT,
        )
    if any(b.status in ("pending", "countered", "accepted") for b in bids):
        raise AppException(
            detail="Cannot withdraw while active or accepted buyer bids exist on this pool.",
            code="POOL_HAS_ACTIVE_BIDS",
            status_code=status.HTTP_409_CONFLICT,
        )

    member = next(
        (m for m in members if m.farmer_id == farmer.id and m.status in ACTIVE_MEMBER_STATUSES),
        None,
    )
    if member is None:
        raise AppException(
            detail="You do not have an active contribution in this pool.",
            code="POOL_MEMBER_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if member.allocated_quantity > Decimal("0.000"):
        raise AppException(
            detail="Contribution already allocated to an order cannot be withdrawn.",
            code="CONTRIBUTION_ALLOCATED",
            status_code=status.HTTP_409_CONFLICT,
        )

    if member.crop_listing_id is not None:
        crop = crop_service.lock_crop_for_transaction(db, member.crop_listing_id)
        crop.quantity = (crop.quantity + member.contributed_quantity).quantize(Decimal("0.001"))
        if crop.status == "in_pool" and crop.archive_reason is None:
            crop.status = "active"
        db.add(crop)

    clean_reason = _clean_text(payload.reason if payload else None) or "Farmer withdrew before pool lock"
    member.status = "withdrawn"
    member.withdrawn_at = utc_now()
    member.withdrawal_reason = clean_reason
    member.share_percentage = Decimal("0.00")
    db.add(member)

    remaining_active = [
        m for m in members if m.id != member.id and m.status in ACTIVE_MEMBER_STATUSES
    ]
    _recompute_pool_quantities_and_shares(pool, remaining_active)
    if pool.status == "target_reached" and pool.current_quantity < pool.target_quantity:
        pool.status = "open"
    db.add(pool)
    for m in remaining_active:
        db.add(m)

    if farmer.id != pool.creator_id:
        notification_service.create_notification(
            db,
            user_id=pool.creator_id,
            notif_type="pool_member_withdrawn",
            title=f"Contribution withdrawn in {pool.title}",
            message=f"{farmer.full_name} withdrew {member.contributed_quantity} {pool.unit} before pool lock.",
            reference_type="pool",
            reference_id=pool.id,
        )

    db.commit()
    return _build_pool_detail(_load_hydrated_pool_or_404(db, pool_id), farmer)


def _assert_creator_or_admin(pool: GroupPool, actor: User) -> None:
    if actor.role != "admin" and pool.creator_id != actor.id:
        raise AppException(
            detail="Only the pool organizer or an administrator can perform this action.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )


def open_pool(db: Session, *, pool_id: UUID, actor: User) -> GroupPoolDetailResponse:
    pool, _, _, _ = _lock_pool_hierarchy(db, pool_id, lock_members=False)
    _assert_creator_or_admin(pool, actor)
    if pool.status != "draft":
        raise AppException(
            detail=f"Only draft pools can be opened (current status: '{pool.status}').",
            code="INVALID_POOL_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )
    if pool.moderation_status != "clear":
        raise AppException(
            detail="Cannot publish a pool that is under moderation review.",
            code="POOL_MODERATED",
            status_code=status.HTTP_409_CONFLICT,
        )
    exp = _as_utc(pool.deadline_at)
    if exp is not None and exp <= utc_now():
        raise AppException(
            detail="Pool deadline is in the past.",
            code="POOL_EXPIRED",
            status_code=status.HTTP_409_CONFLICT,
        )
    pool.status = "open"
    db.add(pool)
    db.commit()
    return _build_pool_detail(_load_hydrated_pool_or_404(db, pool_id), actor)


def lock_pool(db: Session, *, pool_id: UUID, actor: User) -> GroupPoolDetailResponse:
    pool, members, _, _ = _lock_pool_hierarchy(db, pool_id, lock_members=True)
    _assert_creator_or_admin(pool, actor)
    if pool.status not in LOCKABLE_POOL_STATUSES:
        raise AppException(
            detail=f"Cannot lock pool from status '{pool.status}'.",
            code="INVALID_POOL_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )
    active_members = [m for m in members if m.status in ACTIVE_MEMBER_STATUSES]
    if not active_members or pool.current_quantity <= Decimal("0.000"):
        raise AppException(
            detail="At least one active farmer contribution is required before locking the pool.",
            code="POOL_HAS_NO_CONTRIBUTIONS",
            status_code=status.HTTP_409_CONFLICT,
        )
    for m in active_members:
        m.status = "confirmed"
        db.add(m)
    pool.status = "locked"
    db.add(pool)
    db.commit()
    return _build_pool_detail(_load_hydrated_pool_or_404(db, pool_id), actor)


def open_pool_bidding(db: Session, *, pool_id: UUID, actor: User) -> GroupPoolDetailResponse:
    pool, members, _, _ = _lock_pool_hierarchy(db, pool_id, lock_members=True)
    _assert_creator_or_admin(pool, actor)
    if pool.moderation_status != "clear":
        raise AppException(
            detail="Cannot open bidding on a moderated pool.",
            code="POOL_MODERATED",
            status_code=status.HTTP_409_CONFLICT,
        )
    if pool.status not in BID_OPENABLE_POOL_STATUSES:
        raise AppException(
            detail=f"Cannot open bidding from status '{pool.status}'.",
            code="INVALID_POOL_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )
    exp = _as_utc(pool.deadline_at)
    if exp is not None and exp <= utc_now():
        raise AppException(
            detail="Cannot open bidding because the pool deadline has passed.",
            code="POOL_EXPIRED",
            status_code=status.HTTP_409_CONFLICT,
        )
    active_members = [m for m in members if m.status in ACTIVE_MEMBER_STATUSES]
    if not active_members or pool.current_quantity <= Decimal("0.000"):
        raise AppException(
            detail="Add at least one farmer contribution before opening buyer bidding.",
            code="POOL_HAS_NO_CONTRIBUTIONS",
            status_code=status.HTTP_409_CONFLICT,
        )
    for m in active_members:
        m.status = "confirmed"
        db.add(m)
    pool.status = "bidding"
    db.add(pool)
    for m in active_members:
        if m.farmer_id != actor.id:
            notification_service.create_notification(
                db,
                user_id=m.farmer_id,
                notif_type="pool_bidding_opened",
                title=f"Bidding open on {pool.title}",
                message=f"Pool '{pool.title}' ({pool.current_quantity} {pool.unit}) is now open for buyer bids.",
                reference_type="pool",
                reference_id=pool.id,
            )
    db.commit()
    return _build_pool_detail(_load_hydrated_pool_or_404(db, pool_id), actor)


def cancel_pool(
    db: Session,
    *,
    pool_id: UUID,
    actor: User,
    payload: PoolActionNoteRequest | None = None,
) -> GroupPoolDetailResponse:
    pool, members, crops, bids = _lock_pool_hierarchy(
        db, pool_id, lock_members=True, lock_crops=True, lock_bids=True
    )
    _assert_creator_or_admin(pool, actor)
    if pool.status == "cancelled":
        raise AppException(
            detail="Pool is already cancelled.",
            code="POOL_ALREADY_CANCELLED",
            status_code=status.HTTP_409_CONFLICT,
        )
    if pool.status not in CANCELLABLE_POOL_STATUSES:
        raise AppException(
            detail=f"Pool in status '{pool.status}' cannot be cancelled.",
            code="INVALID_POOL_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )
    if any(b.status == "accepted" for b in bids) or pool.allocated_quantity > Decimal("0.000"):
        raise AppException(
            detail="Cannot cancel a pool that already has an accepted bid or active order allocation.",
            code="POOL_HAS_ACTIVE_ORDER",
            status_code=status.HTTP_409_CONFLICT,
        )

    crop_map = {c.id: c for c in crops}
    reason = _clean_text(payload.reason if payload else None) or "Selling pool cancelled by organizer"

    active_members = [m for m in members if m.status in ACTIVE_MEMBER_STATUSES]
    for m in active_members:
        if m.crop_listing_id is not None and m.crop_listing_id in crop_map:
            crop = crop_map[m.crop_listing_id]
            crop.quantity = (crop.quantity + m.contributed_quantity).quantize(Decimal("0.001"))
            if crop.status == "in_pool" and crop.archive_reason is None:
                crop.status = "active"
            db.add(crop)
        m.status = "withdrawn"
        m.withdrawn_at = utc_now()
        m.withdrawal_reason = reason
        m.share_percentage = Decimal("0.00")
        db.add(m)
        if m.farmer_id != actor.id:
            notification_service.create_notification(
                db,
                user_id=m.farmer_id,
                notif_type="pool_cancelled",
                title=f"Pool cancelled: {pool.title}",
                message=f"Your contribution of {m.contributed_quantity} {pool.unit} was restored to your listing.",
                reference_type="pool",
                reference_id=pool.id,
            )

    for b in bids:
        if b.status in ("pending", "countered"):
            b.status = "rejected"
            b.last_actor_role = "farmer"
            db.add(b)
            notification_service.create_notification(
                db,
                user_id=b.buyer_id,
                notif_type="pool_bid_rejected",
                title=f"Pool cancelled: {pool.title}",
                message="The collective selling pool was cancelled before order creation.",
                reference_type="pool",
                reference_id=pool.id,
            )

    pool.current_quantity = Decimal("0.000")
    pool.allocated_quantity = Decimal("0.000")
    pool.status = "cancelled"
    db.add(pool)
    db.commit()
    return _build_pool_detail(_load_hydrated_pool_or_404(db, pool_id), actor)


def complete_pool(db: Session, *, pool_id: UUID, actor: User) -> GroupPoolDetailResponse:
    pool, _, _, _ = _lock_pool_hierarchy(db, pool_id, lock_members=False)
    _assert_creator_or_admin(pool, actor)
    if pool.status not in ("order_created", "sold"):
        raise AppException(
            detail=f"Pool can only be marked completed from 'order_created' status (current: '{pool.status}').",
            code="INVALID_POOL_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )
    linked_orders = list(
        db.scalars(select(Order).where(Order.pool_id == pool.id, Order.status != "cancelled")).all()
    )
    if not linked_orders:
        raise AppException(
            detail="Pool has no active collective order to complete.",
            code="NO_ACTIVE_POOL_ORDER",
            status_code=status.HTTP_409_CONFLICT,
        )
    if any(o.status != "completed" for o in linked_orders):
        raise AppException(
            detail="All collective orders for this pool must be completed before closing the pool.",
            code="ORDERS_NOT_COMPLETED",
            status_code=status.HTTP_409_CONFLICT,
        )
    pool.status = "completed"
    db.add(pool)
    db.commit()
    return _build_pool_detail(_load_hydrated_pool_or_404(db, pool_id), actor)


def place_pool_bid(
    db: Session,
    *,
    pool_id: UUID,
    buyer: User,
    payload: PoolPlaceBidRequest,
) -> GroupPoolDetailResponse:
    pool, _, _, bids = _lock_pool_hierarchy(db, pool_id, lock_members=False, lock_bids=True)
    if pool.moderation_status != "clear":
        raise AppException(
            detail="This selling pool is currently under review and cannot accept bids.",
            code="POOL_MODERATED",
            status_code=status.HTTP_409_CONFLICT,
        )
    if pool.status not in BIDDABLE_POOL_STATUSES:
        raise AppException(
            detail=f"Pool is not open for buyer bids (current status: '{pool.status}').",
            code="POOL_NOT_BIDDABLE",
            status_code=status.HTTP_409_CONFLICT,
        )
    exp = _as_utc(pool.deadline_at)
    if exp is not None and exp <= utc_now():
        raise AppException(
            detail="Pool bidding deadline has passed.",
            code="POOL_EXPIRED",
            status_code=status.HTTP_409_CONFLICT,
        )

    available_qty = (pool.current_quantity - pool.allocated_quantity).quantize(Decimal("0.001"))
    if available_qty <= Decimal("0.000"):
        raise AppException(
            detail="This pool has no remaining unallocated quantity.",
            code="POOL_FULLY_ALLOCATED",
            status_code=status.HTTP_409_CONFLICT,
        )

    req_qty = _q3(payload.quantity_requested or available_qty)
    if req_qty > available_qty:
        raise AppException(
            detail=f"Requested quantity ({req_qty} {pool.unit}) exceeds available pooled quantity ({available_qty} {pool.unit}).",
            code="INSUFFICIENT_POOL_QUANTITY",
            status_code=status.HTTP_409_CONFLICT,
        )

    if any(b.buyer_id == buyer.id and b.status in ("pending", "countered") for b in bids):
        raise AppException(
            detail="You already have an active bid on this pool. Update or withdraw it instead.",
            code="ACTIVE_BID_EXISTS",
            status_code=status.HTTP_409_CONFLICT,
        )

    price = _q2(payload.offered_price_per_unit)
    total = _q2(price * req_qty)
    bid = Bid(
        listing_id=None,
        pool_id=pool.id,
        buyer_id=buyer.id,
        offered_price_per_unit=price,
        quantity_requested=req_qty,
        total_amount=total,
        status="pending",
        last_actor_role="buyer",
        message=_clean_text(payload.message),
        expires_at=payload.expires_at,
    )
    db.add(bid)
    notification_service.create_notification(
        db,
        user_id=pool.creator_id,
        notif_type="pool_bid_placed",
        title=f"New collective bid on {pool.title}",
        message=f"{buyer.full_name} offered ₹{price}/{pool.unit} for {req_qty} {pool.unit}.",
        reference_type="pool",
        reference_id=pool.id,
    )
    db.commit()
    return _build_pool_detail(_load_hydrated_pool_or_404(db, pool_id), buyer)


def update_pool_bid(
    db: Session,
    *,
    pool_id: UUID,
    bid_id: UUID,
    buyer: User,
    payload: PoolUpdateBidRequest,
) -> GroupPoolDetailResponse:
    pool, _, _, bids = _lock_pool_hierarchy(db, pool_id, lock_members=False, lock_bids=True)
    if pool.moderation_status != "clear":
        raise AppException(
            detail="This selling pool is currently under review and cannot update bids.",
            code="POOL_MODERATED",
            status_code=status.HTTP_409_CONFLICT,
        )
    if pool.status not in BIDDABLE_POOL_STATUSES:
        raise AppException(
            detail=f"Pool is not open for buyer bids (current status: '{pool.status}').",
            code="POOL_NOT_BIDDABLE",
            status_code=status.HTTP_409_CONFLICT,
        )
    bid = next((b for b in bids if b.id == bid_id), None)
    if bid is None:
        raise AppException("Bid not found on this pool.", "BID_NOT_FOUND", status.HTTP_404_NOT_FOUND)
    if bid.buyer_id != buyer.id:
        raise AppException("You do not have permission to edit another buyer's bid.", "FORBIDDEN", status.HTTP_403_FORBIDDEN)
    if bid.status not in ("pending", "countered"):
        raise AppException(f"Cannot edit bid in status '{bid.status}'.", "INVALID_BID_TRANSITION", status.HTTP_409_CONFLICT)

    available_qty = (pool.current_quantity - pool.allocated_quantity).quantize(Decimal("0.001"))
    new_qty = _q3(payload.quantity_requested) if payload.quantity_requested is not None else bid.quantity_requested
    if new_qty > available_qty:
        raise AppException(
            detail=f"Requested quantity exceeds available pooled quantity ({available_qty} {pool.unit}).",
            code="INSUFFICIENT_POOL_QUANTITY",
            status_code=status.HTTP_409_CONFLICT,
        )
    new_price = _q2(payload.offered_price_per_unit) if payload.offered_price_per_unit is not None else bid.offered_price_per_unit
    bid.quantity_requested = new_qty
    bid.offered_price_per_unit = new_price
    bid.total_amount = _q2(new_qty * new_price)
    if payload.message is not None:
        bid.message = _clean_text(payload.message)
    bid.status = "pending"
    bid.last_actor_role = "buyer"
    db.add(bid)
    db.commit()
    return _build_pool_detail(_load_hydrated_pool_or_404(db, pool_id), buyer)


def withdraw_pool_bid(
    db: Session,
    *,
    pool_id: UUID,
    bid_id: UUID,
    buyer: User,
) -> GroupPoolDetailResponse:
    _pool, _, _, bids = _lock_pool_hierarchy(db, pool_id, lock_members=False, lock_bids=True)
    bid = next((b for b in bids if b.id == bid_id), None)
    if bid is None:
        raise AppException("Bid not found on this pool.", "BID_NOT_FOUND", status.HTTP_404_NOT_FOUND)
    if bid.buyer_id != buyer.id:
        raise AppException("Forbidden.", "FORBIDDEN", status.HTTP_403_FORBIDDEN)
    if bid.status not in ("pending", "countered"):
        raise AppException(f"Cannot withdraw bid in status '{bid.status}'.", "INVALID_BID_TRANSITION", status.HTTP_409_CONFLICT)
    bid.status = "withdrawn"
    bid.last_actor_role = "buyer"
    db.add(bid)
    db.commit()
    return _build_pool_detail(_load_hydrated_pool_or_404(db, pool_id), buyer)


def accept_pool_bid(
    db: Session,
    *,
    pool_id: UUID,
    bid_id: UUID,
    actor: User,
    payload: PoolAcceptBidRequest | None = None,
) -> GroupPoolDetailResponse:
    """
    Atomically accept a collective pool bid, create the buyer Order, and persist
    deterministic pro-rata GroupOrderAllocation rows for all contributing farmers.
    Idempotent on retries if an Order already exists for `bid_id`.
    """
    pool, members, _, bids = _lock_pool_hierarchy(
        db, pool_id, lock_members=True, lock_bids=True
    )
    _assert_creator_or_admin(pool, actor)

    bid = next((b for b in bids if b.id == bid_id), None)
    if bid is None:
        raise AppException("Bid not found on this pool.", "BID_NOT_FOUND", status.HTTP_404_NOT_FOUND)

    existing_order = db.scalar(
        select(Order)
        .where(Order.bid_id == bid.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if existing_order is not None:
        return _build_pool_detail(_load_hydrated_pool_or_404(db, pool_id), actor)

    if pool.moderation_status != "clear":
        raise AppException(
            detail="Cannot accept a bid while pool is under moderation review.",
            code="POOL_MODERATED",
            status_code=status.HTTP_409_CONFLICT,
        )
    if pool.status not in BIDDABLE_POOL_STATUSES:
        raise AppException(
            detail=f"Pool in status '{pool.status}' cannot accept bids.",
            code="INVALID_POOL_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )
    if bid.status not in ("pending", "countered"):
        raise AppException(
            detail=f"Only pending or countered bids can be accepted (current bid status: '{bid.status}').",
            code="BID_NOT_ACCEPTABLE",
            status_code=status.HTTP_409_CONFLICT,
        )

    available_qty = (pool.current_quantity - pool.allocated_quantity).quantize(Decimal("0.001"))
    if bid.quantity_requested > available_qty:
        raise AppException(
            detail=f"Bid quantity ({bid.quantity_requested} {pool.unit}) exceeds remaining pool stock ({available_qty} {pool.unit}).",
            code="INSUFFICIENT_POOL_QUANTITY",
            status_code=status.HTTP_409_CONFLICT,
        )

    try:
        shares = compute_pro_rata_allocations(
            members,
            quantity_to_allocate=bid.quantity_requested,
            agreed_price_per_unit=bid.offered_price_per_unit,
        )
    except ValueError as exc:
        raise AppException(
            detail=str(exc),
            code="ALLOCATION_INVALID_ROUNDING",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        ) from exc

    buyer = db.get(User, bid.buyer_id)
    if buyer is None:
        raise AppException("Bid buyer account not found.", "BUYER_NOT_FOUND", status.HTTP_404_NOT_FOUND)

    delivery_address = (
        _clean_text(payload.delivery_address if payload else None)
        or _clean_text(buyer.address)
        or f"{buyer.district}, {buyer.state}"
    )
    delivery_district = _clean_text(payload.delivery_district if payload else None) or buyer.district
    delivery_state = _clean_text(payload.delivery_state if payload else None) or buyer.state
    logistics_notes = _clean_text(payload.logistics_notes if payload else None)

    from app.services import order_service

    order_total = sum((s.allocated_amount for s in shares), Decimal("0.00")).quantize(Decimal("0.01"))
    order_number = order_service._next_order_number(db)

    order = Order(
        order_number=order_number,
        buyer_id=buyer.id,
        farmer_id=None,
        listing_id=None,
        bid_id=bid.id,
        pool_id=pool.id,
        crop_name=pool.crop_name,
        crop_category=pool.category,
        crop_variety=pool.variety,
        crop_quality_grade=pool.quality_grade,
        quantity=bid.quantity_requested,
        unit=pool.unit,
        agreed_price_per_unit=bid.offered_price_per_unit,
        total_amount=order_total,
        delivery_address=delivery_address,
        delivery_district=delivery_district,
        delivery_state=delivery_state,
        logistics_notes=logistics_notes,
        status="confirmed",
        confirmed_at=utc_now(),
        payment_status="pending",
        inventory_deducted=True,
        inventory_restored=False,
        is_demo=pool.is_demo,
    )
    db.add(order)
    db.flush()

    db.add(
        OrderHistory(
            order_id=order.id,
            actor_id=actor.id,
            actor_role="farmer" if actor.role == "farmer" else "admin",
            previous_status=None,
            new_status="confirmed",
            action="pool_bid_accepted",
            note=(
                logistics_notes
                or f"Collective pool '{pool.title}' accepted buyer bid at ₹{bid.offered_price_per_unit}/{pool.unit}."
            ),
        )
    )

    active_members = [m for m in members if m.status in ACTIVE_MEMBER_STATUSES]
    for m in active_members:
        m.status = "confirmed"
        db.add(m)

    for share in shares:
        share.member.allocated_quantity = (
            share.member.allocated_quantity + share.allocated_quantity
        ).quantize(Decimal("0.001"))
        db.add(share.member)

        member_farmer = db.get(User, share.member.farmer_id)
        alloc = GroupOrderAllocation(
            order_id=order.id,
            pool_id=pool.id,
            member_id=share.member.id,
            farmer_id=share.member.farmer_id,
            crop_listing_id=share.member.crop_listing_id,
            contributed_quantity_snapshot=share.member.contributed_quantity,
            allocated_quantity=share.allocated_quantity,
            allocation_share_percentage=share.allocated_share_percentage,
            agreed_price_per_unit=bid.offered_price_per_unit,
            allocated_amount=share.allocated_amount,
            payout_status="pending_settlement",
            pickup_state=member_farmer.state if member_farmer else pool.state,
            pickup_district=member_farmer.district if member_farmer else pool.district,
            pickup_location_note=(
                f"{member_farmer.village_or_city}, {member_farmer.district}"
                if member_farmer and member_farmer.village_or_city
                else (member_farmer.district if member_farmer else pool.district)
            ),
        )
        db.add(alloc)
        notification_service.create_notification(
            db,
            user_id=share.member.farmer_id,
            notif_type="pool_order_created",
            title=f"Collective order {order_number} confirmed",
            message=(
                f"Pool '{pool.title}' accepted a bid: your allocation is "
                f"{share.allocated_quantity} {pool.unit} (₹{share.allocated_amount})."
            ),
            reference_type="order",
            reference_id=order.id,
        )

    bid.status = "accepted"
    bid.last_actor_role = "farmer"
    db.add(bid)

    pool.allocated_quantity = (pool.allocated_quantity + bid.quantity_requested).quantize(
        Decimal("0.001")
    )
    remaining_after = (pool.current_quantity - pool.allocated_quantity).quantize(Decimal("0.001"))
    if remaining_after <= Decimal("0.000"):
        pool.status = "order_created"
    else:
        pool.status = "bidding"
    db.add(pool)

    # Reject competing pending/countered bids once remaining pool stock reaches 0
    if remaining_after <= Decimal("0.000"):
        for other in bids:
            if other.id != bid.id and other.status in ("pending", "countered"):
                other.status = "rejected"
                other.last_actor_role = "farmer"
                db.add(other)
                notification_service.create_notification(
                    db,
                    user_id=other.buyer_id,
                    notif_type="pool_bid_rejected",
                    title=f"Another bid was accepted on {pool.title}",
                    message=f"Pool '{pool.title}' committed its available volume to another offer.",
                    reference_type="pool",
                    reference_id=pool.id,
                )

    notification_service.create_notification(
        db,
        user_id=buyer.id,
        notif_type="pool_order_created",
        title=f"Collective pool order {order_number} confirmed",
        message=(
            f"Your bid on '{pool.title}' ({bid.quantity_requested} {pool.unit} at "
            f"₹{bid.offered_price_per_unit}/{pool.unit}) was accepted."
        ),
        reference_type="order",
        reference_id=order.id,
    )

    db.commit()
    return _build_pool_detail(_load_hydrated_pool_or_404(db, pool_id), actor)


def list_my_allocations(
    db: Session,
    *,
    farmer: User,
    payout_status: AllocationPayoutStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[GroupOrderAllocationResponse]:
    conditions = [GroupOrderAllocation.farmer_id == farmer.id]
    if payout_status:
        conditions.append(GroupOrderAllocation.payout_status == payout_status)

    total = int(
        db.scalar(select(func.count(GroupOrderAllocation.id)).where(*conditions)) or 0
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    rows = (
        db.scalars(
            select(GroupOrderAllocation)
            .options(
                joinedload(GroupOrderAllocation.farmer),
                joinedload(GroupOrderAllocation.order),
                joinedload(GroupOrderAllocation.pool),
            )
            .where(*conditions)
            .order_by(GroupOrderAllocation.created_at.desc(), GroupOrderAllocation.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    return PaginatedResponse[GroupOrderAllocationResponse](
        items=[_build_allocation_response(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def list_admin_pools(
    db: Session,
    *,
    admin: User,
    moderation_status: PoolModerationStatus | None = None,
    status_filter: PoolStatus | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[GroupPoolSummaryResponse]:
    conditions = []
    if moderation_status:
        conditions.append(GroupPool.moderation_status == moderation_status)
    if status_filter:
        conditions.append(GroupPool.status == status_filter)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                GroupPool.title.ilike(pattern),
                GroupPool.crop_name.ilike(pattern),
                GroupPool.district.ilike(pattern),
                GroupPool.state.ilike(pattern),
            )
        )

    total = int(db.scalar(select(func.count(GroupPool.id)).where(*conditions)) or 0)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    rows = (
        db.scalars(
            select(GroupPool)
            .options(
                joinedload(GroupPool.creator),
                selectinload(GroupPool.members),
                selectinload(GroupPool.bids),
                selectinload(GroupPool.orders),
            )
            .where(*conditions)
            .order_by(GroupPool.created_at.desc(), GroupPool.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .all()
    )
    return PaginatedResponse[GroupPoolSummaryResponse](
        items=[_build_pool_summary(r, admin) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def moderate_pool(
    db: Session,
    *,
    pool_id: UUID,
    admin: User,
    payload: PoolModerationRequest,
) -> GroupPoolDetailResponse:
    pool, _, _, _ = _lock_pool_hierarchy(db, pool_id, lock_members=False)
    prev_mod = pool.moderation_status
    reason = _clean_text(payload.moderation_reason)
    if payload.moderation_status != "clear" and not reason:
        raise AppException(
            detail="A moderation reason is required when flagging, reviewing, or archiving a pool.",
            code="MODERATION_REASON_REQUIRED",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    pool.moderation_status = payload.moderation_status
    pool.moderation_reason = reason
    pool.moderated_at = utc_now()
    pool.moderated_by_id = admin.id
    db.add(pool)

    audit_service.record_admin_audit(
        db,
        admin_id=admin.id,
        action=f"pool_moderation_{payload.moderation_status}",
        target_type="group_pool",
        target_id=pool.id,
        details={
            "previous_moderation_status": prev_mod,
            "new_moderation_status": payload.moderation_status,
            "reason": reason,
        },
    )
    notification_service.create_notification(
        db,
        user_id=pool.creator_id,
        notif_type="pool_moderation",
        title=f"Moderation update on '{pool.title}'",
        message=(
            f"Pool moderation status updated to '{payload.moderation_status.replace('_', ' ')}'."
            + (f" Reason: {reason}" if reason else "")
        ),
        reference_type="pool",
        reference_id=pool.id,
    )
    db.commit()
    return _build_pool_detail(_load_hydrated_pool_or_404(db, pool_id), admin)


def list_admin_allocations(
    db: Session,
    *,
    payout_status: AllocationPayoutStatus | None = None,
    pool_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[GroupOrderAllocationResponse]:
    conditions = []
    if payout_status:
        conditions.append(GroupOrderAllocation.payout_status == payout_status)
    if pool_id:
        conditions.append(GroupOrderAllocation.pool_id == pool_id)

    total = int(
        db.scalar(select(func.count(GroupOrderAllocation.id)).where(*conditions)) or 0
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    rows = (
        db.scalars(
            select(GroupOrderAllocation)
            .options(
                joinedload(GroupOrderAllocation.farmer),
                joinedload(GroupOrderAllocation.order),
                joinedload(GroupOrderAllocation.pool),
            )
            .where(*conditions)
            .order_by(GroupOrderAllocation.created_at.desc(), GroupOrderAllocation.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    return PaginatedResponse[GroupOrderAllocationResponse](
        items=[_build_allocation_response(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def settle_allocation_manually(
    db: Session,
    *,
    allocation_id: UUID,
    admin: User,
    payload: AllocationSettleRequest,
) -> GroupOrderAllocationResponse:
    # Enforce canonical lock hierarchy: Order -> GroupOrderAllocation
    alloc_meta = db.execute(
        select(GroupOrderAllocation.id, GroupOrderAllocation.order_id).where(
            GroupOrderAllocation.id == allocation_id
        )
    ).first()
    if alloc_meta is None:
        raise AppException(
            detail="Group order allocation not found.",
            code="ALLOCATION_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    order = db.scalar(
        select(Order)
        .where(Order.id == alloc_meta.order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if order is None:
        raise AppException(
            detail="Linked order not found for allocation settlement.",
            code="ORDER_PAYMENT_NOT_CAPTURED",
            status_code=status.HTTP_409_CONFLICT,
        )

    alloc = db.scalar(
        select(GroupOrderAllocation)
        .where(GroupOrderAllocation.id == allocation_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if alloc is None:
        raise AppException(
            detail="Group order allocation not found.",
            code="ALLOCATION_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if alloc.payout_status == "settled_manually":
        raise AppException(
            detail="This farmer allocation has already been marked settled manually.",
            code="ALLOCATION_ALREADY_SETTLED",
            status_code=status.HTTP_409_CONFLICT,
        )
    if alloc.payout_status != "ready_for_manual_payout":
        raise AppException(
            detail=(
                f"Allocation cannot be manually settled from status '{alloc.payout_status}'. "
                "Buyer payment must be verified and captured first."
            ),
            code="ALLOCATION_NOT_READY_FOR_SETTLEMENT",
            status_code=status.HTTP_409_CONFLICT,
        )
    if order.status == "cancelled" or order.payment_status != "paid":
        raise AppException(
            detail="Linked order payment must be 'paid' and uncancelled before manual farmer settlement.",
            code="ORDER_PAYMENT_NOT_CAPTURED",
            status_code=status.HTTP_409_CONFLICT,
        )

    note = _clean_text(payload.settlement_note)
    alloc.payout_status = "settled_manually"
    alloc.settlement_reference = payload.settlement_reference
    alloc.settled_at = utc_now()
    db.add(alloc)

    audit_service.record_admin_audit(
        db,
        admin_id=admin.id,
        action="pool_allocation_settled_manually",
        target_type="group_order_allocation",
        target_id=alloc.id,
        details={
            "order_id": str(alloc.order_id),
            "pool_id": str(alloc.pool_id),
            "farmer_id": str(alloc.farmer_id),
            "allocated_amount": str(alloc.allocated_amount),
            "settlement_reference": payload.settlement_reference,
            "settlement_note": note,
        },
    )
    notification_service.create_notification(
        db,
        user_id=alloc.farmer_id,
        notif_type="pool_allocation_settled",
        title=f"Manual settlement recorded (₹{alloc.allocated_amount})",
        message=(
            f"Administrator recorded manual settlement reference '{payload.settlement_reference}' "
            f"for your allocation in order {order.order_number}."
        ),
        reference_type="order",
        reference_id=order.id,
    )
    db.commit()

    hydrated = db.scalar(
        select(GroupOrderAllocation)
        .options(
            joinedload(GroupOrderAllocation.farmer),
            joinedload(GroupOrderAllocation.order),
            joinedload(GroupOrderAllocation.pool),
        )
        .where(GroupOrderAllocation.id == alloc.id)
    )
    assert hydrated is not None
    return _build_allocation_response(hydrated)
