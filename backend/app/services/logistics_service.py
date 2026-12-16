from datetime import datetime, timedelta, timezone
import math
import re
import threading
from typing import Any
from uuid import UUID

from fastapi import status
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppException
from app.core.security import hash_password
from app.db.base import utc_now
from app.models.crop import CropListing
from app.models.logistics import (
    BuyerAddress,
    Delivery,
    DeliveryHistory,
    DeliveryProof,
    TransporterProfile,
)
from app.models.order import Order, OrderHistory
from app.models.pool import GroupOrderAllocation, GroupPool
from app.models.system import Notification
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.logistics import (
    AdminAssignTransporterRequest,
    AdminCreateTransporterRequest,
    AdminLogisticsDashboardResponse,
    AdminUpdateTransporterStatusRequest,
    BuyerAddressCreateRequest,
    BuyerAddressResponse,
    BuyerAddressUpdateRequest,
    CancelDeliveryRequest,
    CreateDeliveryRequest,
    DeliveryActionNoteRequest,
    DeliveryAddressSnapshotSchema,
    DeliveryAttemptRequest,
    DeliveryDetailResponse,
    DeliveryHistoryResponse,
    DeliveryProofResponse,
    DeliveryProofSubmitRequest,
    DeliveryScheduleRequest,
    DeliverySummaryResponse,
    PickupAddressSnapshotSchema,
    PublicTransporterSummary,
    TransporterAvailability,
    TransporterSummaryResponse,
)
from app.services import audit_service, auth_service, notification_service

PRE_PICKUP_CANCELLABLE_STATUSES = {
    "requested",
    "awaiting_transporter",
    "assigned",
    "pickup_scheduled",
    "ready_for_pickup",
}
REASSIGNABLE_STATUSES = {"assigned", "pickup_scheduled", "ready_for_pickup"}
TERMINAL_DELIVERY_STATUSES = {"completed", "cancelled", "failed"}
UNSAFE_REF_PATTERN = re.compile(r"(\.\.|\\|\x00|^\s*(javascript|data|vbscript):)", re.IGNORECASE)
_sqlite_del_lock = threading.Lock()


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _validate_storage_reference(ref: str | None) -> str | None:
    cleaned = _clean_text(ref)
    if cleaned is None:
        return None
    if UNSAFE_REF_PATTERN.search(cleaned):
        raise AppException(
            detail="Unsafe proof storage reference rejected.",
            code="INVALID_PROOF_REFERENCE",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    return cleaned


def _next_delivery_reference(db: Session) -> str:
    year = utc_now().year
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        seq_val = db.execute(text("SELECT nextval('delivery_reference_seq')")).scalar_one()
        return f"DEL-{year}-{int(seq_val):06d}"

    with _sqlite_del_lock:
        existing_count = db.scalar(
            select(func.count(Delivery.id)).where(Delivery.delivery_reference.like(f"DEL-{year}-%"))
        )
        candidate = int(existing_count or 0) + 1
        while (
            db.scalar(
                select(Delivery.id).where(
                    Delivery.delivery_reference == f"DEL-{year}-{candidate:06d}"
                )
            )
            is not None
        ):
            candidate += 1
        return f"DEL-{year}-{candidate:06d}"


def _create_notification_once(
    db: Session,
    *,
    user_id: UUID | None,
    notif_type: str,
    title: str,
    message: str,
    reference_id: UUID,
) -> None:
    if user_id is None:
        return
    existing = db.scalar(
        select(Notification.id).where(
            Notification.user_id == user_id,
            Notification.type == notif_type,
            Notification.reference_type == "delivery",
            Notification.reference_id == reference_id,
        )
    )
    if existing is not None:
        return
    notification_service.create_notification(
        db,
        user_id=user_id,
        notif_type=notif_type,
        title=title,
        message=message,
        reference_type="delivery",
        reference_id=reference_id,
    )


def _record_delivery_event(
    db: Session,
    *,
    delivery: Delivery,
    actor: User,
    previous_status: str | None,
    new_status: str,
    event_type: str,
    note: str | None = None,
) -> None:
    db.add(
        DeliveryHistory(
            delivery_id=delivery.id,
            actor_id=actor.id,
            actor_role=actor.role,  # type: ignore[arg-type]
            previous_status=previous_status,
            new_status=new_status,
            event_type=event_type,
            note=_clean_text(note),
        )
    )


def _record_proof_once(
    db: Session,
    *,
    delivery: Delivery,
    actor: User,
    proof_type: str,
    reference_code: str,
    storage_reference: str | None = None,
    note: str | None = None,
    verification_status: str = "recorded",
) -> DeliveryProof:
    existing = db.scalar(
        select(DeliveryProof).where(
            DeliveryProof.delivery_id == delivery.id,
            DeliveryProof.proof_type == proof_type,
            DeliveryProof.actor_role == actor.role,
        )
    )
    if existing is not None:
        raise AppException(
            detail=f"{proof_type.replace('_', ' ').title()} has already been recorded for this delivery.",
            code="DUPLICATE_DELIVERY_PROOF",
            status_code=status.HTTP_409_CONFLICT,
        )
    proof = DeliveryProof(
        delivery_id=delivery.id,
        uploaded_by_id=actor.id,
        actor_role=actor.role,
        proof_type=proof_type,
        reference_code=reference_code.strip(),
        storage_reference=_validate_storage_reference(storage_reference),
        note=_clean_text(note),
        verification_status=verification_status,
    )
    try:
        with db.begin_nested():
            db.add(proof)
            db.flush()
    except IntegrityError as exc:
        raise AppException(
            detail="Duplicate confirmation or proof rejected.",
            code="DUPLICATE_DELIVERY_PROOF",
            status_code=status.HTTP_409_CONFLICT,
        ) from exc
    return proof


def _validate_schedule_window(
    pickup_at: datetime | None,
    delivery_at: datetime | None,
) -> tuple[datetime | None, datetime | None]:
    p_utc = _as_utc(pickup_at)
    d_utc = _as_utc(delivery_at)
    now_grace = utc_now() - timedelta(minutes=5)
    if p_utc is not None and p_utc < now_grace:
        raise AppException(
            detail="Scheduled pickup date/time cannot be in the past.",
            code="INVALID_SCHEDULE_TIME",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    if d_utc is not None and d_utc < now_grace:
        raise AppException(
            detail="Expected delivery date/time cannot be in the past.",
            code="INVALID_SCHEDULE_TIME",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    if p_utc is not None and d_utc is not None and d_utc < p_utc:
        raise AppException(
            detail="Expected delivery time cannot precede scheduled pickup time.",
            code="INVALID_SCHEDULE_TIME",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    return p_utc, d_utc


def _sync_order_status_from_delivery(
    db: Session,
    *,
    order: Order,
    delivery: Delivery,
    actor: User,
    target_order_status: str,
    note: str,
) -> None:
    """
    Advance Order status safely forward without altering payment state or crop stock.
    """
    rank = {
        "placed": 1,
        "confirmed": 2,
        "processing": 3,
        "ready_for_pickup": 4,
        "dispatched": 5,
        "delivered": 6,
        "completed": 7,
    }
    if order.status in ("cancelled", "disputed"):
        return
    cur_rank = rank.get(order.status, 0)
    tgt_rank = rank.get(target_order_status, 0)
    if tgt_rank <= cur_rank:
        return

    prev = order.status
    order.status = target_order_status
    now = utc_now()
    if target_order_status in ("ready_for_pickup", "dispatched", "delivered", "completed") and order.confirmed_at is None:
        order.confirmed_at = now
    if target_order_status == "completed":
        order.completed_at = now
    db.add(order)
    db.add(
        OrderHistory(
            order_id=order.id,
            actor_id=actor.id,
            actor_role=actor.role if actor.role in ("buyer", "farmer", "admin") else "admin",  # type: ignore[arg-type]
            previous_status=prev,
            new_status=target_order_status,
            action=f"logistics_{target_order_status}",
            note=f"{delivery.delivery_reference}: {note}",
        )
    )


def _lock_order_then_deliveries(db: Session, order_id: UUID) -> tuple[Order, list[Delivery]]:
    """Lock Order first, then associated Delivery rows strictly in `orders -> deliveries` order."""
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
    deliveries = list(
        db.scalars(
            select(Delivery)
            .where(Delivery.order_id == order.id)
            .order_by(Delivery.created_at.asc(), Delivery.id.asc())
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()
    )
    return order, deliveries


def _lock_order_and_delivery_by_id(
    db: Session, delivery_id: UUID
) -> tuple[Order, Delivery, list[Delivery]]:
    meta = db.execute(
        select(Delivery.id, Delivery.order_id).where(Delivery.id == delivery_id)
    ).first()
    if meta is None:
        raise AppException(
            detail="Delivery not found.",
            code="DELIVERY_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    order, deliveries = _lock_order_then_deliveries(db, meta.order_id)
    target = next((d for d in deliveries if d.id == delivery_id), None)
    if target is None:
        raise AppException(
            detail="Delivery not found.",
            code="DELIVERY_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return order, target, deliveries


def _load_hydrated_delivery_or_404(db: Session, delivery_id: UUID) -> Delivery:
    delivery = db.scalar(
        select(Delivery)
        .options(
            joinedload(Delivery.order).joinedload(Order.pool),
            joinedload(Delivery.order).joinedload(Order.allocations),
            joinedload(Delivery.farmer),
            joinedload(Delivery.buyer),
            joinedload(Delivery.transporter).joinedload(User.transporter_profile),
            joinedload(Delivery.history).joinedload(DeliveryHistory.actor),
            joinedload(Delivery.proofs).joinedload(DeliveryProof.uploaded_by),
        )
        .where(Delivery.id == delivery_id)
    )
    if delivery is None:
        raise AppException(
            detail="Delivery not found.",
            code="DELIVERY_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return delivery


def _build_public_transporter_summary(
    transporter_user: User | None,
    *,
    include_phone: bool = True,
) -> PublicTransporterSummary | None:
    if transporter_user is None or transporter_user.transporter_profile is None:
        return None
    tp = transporter_user.transporter_profile
    return PublicTransporterSummary(
        user_id=tp.user_id,
        display_name=tp.display_name,
        transport_business_name=tp.transport_business_name,
        vehicle_type=tp.vehicle_type,  # type: ignore[arg-type]
        vehicle_registration_ref=tp.vehicle_registration_ref,
        service_regions=list(tp.service_regions or []),
        availability_status=tp.availability_status,  # type: ignore[arg-type]
        account_status=tp.account_status,  # type: ignore[arg-type]
        phone_number=tp.phone_number if include_phone else None,
    )


def _to_delivery_summary(delivery: Delivery, *, viewer_role: str) -> DeliverySummaryResponse:
    raw_delivery_snap = delivery.delivery_address_snapshot
    sanitized_delivery_snap: DeliveryAddressSnapshotSchema | None = None
    if isinstance(raw_delivery_snap, dict):
        snap_copy = dict(raw_delivery_snap)
        if viewer_role == "farmer":
            # Protect buyer recipient phone from farmer list/detail unless needed
            snap_copy["recipient_phone"] = None
        sanitized_delivery_snap = DeliveryAddressSnapshotSchema(**snap_copy)

    return DeliverySummaryResponse(
        id=delivery.id,
        delivery_reference=delivery.delivery_reference,
        order_id=delivery.order_id,
        order_number=delivery.order.order_number if delivery.order else "",
        crop_name=delivery.order.crop_name if delivery.order else "",
        quantity=str(delivery.order.quantity) if delivery.order else "0",
        unit=delivery.order.unit if delivery.order else "kg",
        order_status=delivery.order.status if delivery.order else "placed",
        delivery_method=delivery.delivery_method,  # type: ignore[arg-type]
        status=delivery.status,  # type: ignore[arg-type]
        is_active_attempt=delivery.is_active_attempt,
        pickup_address_snapshot=PickupAddressSnapshotSchema(**delivery.pickup_address_snapshot),
        delivery_address_snapshot=sanitized_delivery_snap,
        delivery_instructions=delivery.delivery_instructions,
        scheduled_pickup_at=delivery.scheduled_pickup_at,
        scheduled_delivery_at=delivery.scheduled_delivery_at,
        transporter_acknowledged_at=delivery.transporter_acknowledged_at,
        farmer_ready_at=delivery.farmer_ready_at,
        pickup_confirmed_at=delivery.pickup_confirmed_at,
        dispatched_at=delivery.dispatched_at,
        last_attempt_at=delivery.last_attempt_at,
        delivered_at=delivery.delivered_at,
        completed_at=delivery.completed_at,
        cancelled_at=delivery.cancelled_at,
        failed_at=delivery.failed_at,
        failure_reason=delivery.failure_reason,
        cancellation_reason=delivery.cancellation_reason,
        transporter=_build_public_transporter_summary(
            delivery.transporter,
            include_phone=viewer_role in ("buyer", "farmer", "admin", "transporter"),
        ),
        created_at=delivery.created_at,
        updated_at=delivery.updated_at,
    )


def _to_delivery_detail(delivery: Delivery, *, current_user: User) -> DeliveryDetailResponse:
    summary = _to_delivery_summary(delivery, viewer_role=current_user.role)
    ordered_hist = sorted(
        list(delivery.history or []),
        key=lambda h: (_as_utc(h.created_at) or utc_now(), str(h.id)),
    )
    ordered_proofs = sorted(
        list(delivery.proofs or []),
        key=lambda p: (_as_utc(p.created_at) or utc_now(), str(p.id)),
    )
    return DeliveryDetailResponse(
        **summary.model_dump(),
        history=[
            DeliveryHistoryResponse(
                id=h.id,
                delivery_id=h.delivery_id,
                actor_role=h.actor_role,  # type: ignore[arg-type]
                actor_name=h.actor.full_name if h.actor else h.actor_role.title(),
                is_self=h.actor_id == current_user.id,
                previous_status=h.previous_status,
                new_status=h.new_status,
                event_type=h.event_type,
                note=h.note,
                created_at=h.created_at,
            )
            for h in ordered_hist
        ],
        proofs=[
            DeliveryProofResponse(
                id=p.id,
                delivery_id=p.delivery_id,
                actor_role=p.actor_role,  # type: ignore[arg-type]
                uploaded_by_name=p.uploaded_by.full_name if p.uploaded_by else p.actor_role.title(),
                proof_type=p.proof_type,  # type: ignore[arg-type]
                reference_code=p.reference_code,
                storage_reference=p.storage_reference,
                note=p.note,
                verification_status=p.verification_status,  # type: ignore[arg-type]
                created_at=p.created_at,
            )
            for p in ordered_proofs
        ],
    )


# ---------------------------------------------------------------------------
# Buyer Address Management
# ---------------------------------------------------------------------------


def list_buyer_addresses(db: Session, buyer: User) -> list[BuyerAddressResponse]:
    rows = db.scalars(
        select(BuyerAddress)
        .where(BuyerAddress.buyer_id == buyer.id)
        .order_by(BuyerAddress.is_default.desc(), BuyerAddress.created_at.desc())
    ).all()
    return [BuyerAddressResponse.model_validate(r) for r in rows]


def create_buyer_address(
    db: Session, buyer: User, payload: BuyerAddressCreateRequest
) -> BuyerAddressResponse:
    if payload.is_default:
        existing_defaults = db.scalars(
            select(BuyerAddress).where(
                BuyerAddress.buyer_id == buyer.id, BuyerAddress.is_default.is_(True)
            )
        ).all()
        for row in existing_defaults:
            row.is_default = False
            db.add(row)

    addr = BuyerAddress(
        buyer_id=buyer.id,
        label=payload.label.strip(),
        recipient_name=payload.recipient_name.strip(),
        recipient_phone=payload.recipient_phone.strip(),
        address_line=payload.address_line.strip(),
        locality=_clean_text(payload.locality),
        city=payload.city.strip(),
        district=payload.district.strip(),
        state=payload.state.strip(),
        postal_code=payload.postal_code.strip(),
        delivery_instructions=_clean_text(payload.delivery_instructions),
        is_default=payload.is_default,
    )
    db.add(addr)
    db.commit()
    db.refresh(addr)
    return BuyerAddressResponse.model_validate(addr)


def update_buyer_address(
    db: Session, buyer: User, address_id: UUID, payload: BuyerAddressUpdateRequest
) -> BuyerAddressResponse:
    addr = db.get(BuyerAddress, address_id)
    if addr is None:
        raise AppException("Address not found.", "ADDRESS_NOT_FOUND", status.HTTP_404_NOT_FOUND)
    if addr.buyer_id != buyer.id:
        raise AppException("Forbidden.", "FORBIDDEN", status.HTTP_403_FORBIDDEN)

    if payload.is_default and not addr.is_default:
        for row in db.scalars(
            select(BuyerAddress).where(
                BuyerAddress.buyer_id == buyer.id,
                BuyerAddress.is_default.is_(True),
                BuyerAddress.id != addr.id,
            )
        ).all():
            row.is_default = False
            db.add(row)

    addr.label = payload.label.strip()
    addr.recipient_name = payload.recipient_name.strip()
    addr.recipient_phone = payload.recipient_phone.strip()
    addr.address_line = payload.address_line.strip()
    addr.locality = _clean_text(payload.locality)
    addr.city = payload.city.strip()
    addr.district = payload.district.strip()
    addr.state = payload.state.strip()
    addr.postal_code = payload.postal_code.strip()
    addr.delivery_instructions = _clean_text(payload.delivery_instructions)
    addr.is_default = payload.is_default
    db.add(addr)
    db.commit()
    db.refresh(addr)
    return BuyerAddressResponse.model_validate(addr)


def delete_buyer_address(db: Session, buyer: User, address_id: UUID) -> dict[str, str]:
    addr = db.get(BuyerAddress, address_id)
    if addr is None:
        raise AppException("Address not found.", "ADDRESS_NOT_FOUND", status.HTTP_404_NOT_FOUND)
    if addr.buyer_id != buyer.id:
        raise AppException("Forbidden.", "FORBIDDEN", status.HTTP_403_FORBIDDEN)
    db.delete(addr)
    db.commit()
    return {"message": "Address deleted."}


# ---------------------------------------------------------------------------
# Buyer Delivery Creation & Lifecycle Actions
# ---------------------------------------------------------------------------


def create_delivery_for_order(
    db: Session,
    *,
    buyer: User,
    order_id: UUID,
    payload: CreateDeliveryRequest,
) -> DeliveryDetailResponse:
    order, existing_deliveries = _lock_order_then_deliveries(db, order_id)

    if order.buyer_id != buyer.id:
        raise AppException(
            detail="You do not have permission to configure delivery for another buyer's order.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if order.status in ("cancelled", "completed"):
        raise AppException(
            detail=f"Cannot create delivery for order in terminal status '{order.status}'.",
            code="ORDER_NOT_ELIGIBLE_FOR_DELIVERY",
            status_code=status.HTTP_409_CONFLICT,
        )

    if any(d.is_active_attempt for d in existing_deliveries):
        raise AppException(
            detail="An active delivery request already exists for this order.",
            code="ACTIVE_DELIVERY_ALREADY_EXISTS",
            status_code=status.HTTP_409_CONFLICT,
        )

    pickup_at, delivery_at = _validate_schedule_window(
        payload.scheduled_pickup_at, payload.scheduled_delivery_at
    )

    farmer_user = db.get(User, order.farmer_id) if order.farmer_id else None
    crop_row = db.get(CropListing, order.listing_id) if order.listing_id else None
    pool_row = db.get(GroupPool, order.pool_id) if order.pool_id else None
    pool_allocs: list[GroupOrderAllocation] = []

    if farmer_user is not None or crop_row is not None:
        pickup_district = (crop_row.district if crop_row else None) or (
            farmer_user.district if farmer_user else order.delivery_district
        )
        pickup_state = (crop_row.state if crop_row else None) or (
            farmer_user.state if farmer_user else order.delivery_state
        )
        pickup_locality = farmer_user.village_or_city if farmer_user else None
        pickup_line = _clean_text(farmer_user.address if farmer_user else None) or (
            f"{pickup_locality}, {pickup_district}, {pickup_state}"
            if pickup_locality
            else f"{pickup_district}, {pickup_state}"
        )
        pickup_snapshot: dict[str, Any] = {
            "contact_name": farmer_user.full_name if farmer_user else "Verified Farm Dispatch",
            "address_line": pickup_line,
            "locality": pickup_locality,
            "district": pickup_district,
            "state": pickup_state,
            "is_multi_origin": False,
            "origin_districts": [],
        }
    elif pool_row is not None:
        pool_allocs = list(
            db.scalars(
                select(GroupOrderAllocation)
                .options(joinedload(GroupOrderAllocation.farmer))
                .where(GroupOrderAllocation.order_id == order.id)
            ).all()
        )
        origin_districts = sorted(
            {
                f"{a.farmer.district}, {a.farmer.state}"
                for a in pool_allocs
                if a.farmer is not None
            }
        )
        origin_text = "; ".join(origin_districts) if origin_districts else f"{pool_row.district}, {pool_row.state}"
        pickup_district = pool_row.district
        pickup_state = pool_row.state
        pickup_locality = pool_row.title
        pickup_snapshot = {
            "contact_name": f"Collective Pool: {pool_row.title}",
            "address_line": (
                f"Multi-origin collective pool pickup across {len(pool_allocs) or 1} "
                f"participating farm(s) ({origin_text}). Coordinate origin pickups with organizer."
            ),
            "locality": pool_row.title,
            "district": pool_row.district,
            "state": pool_row.state,
            "is_multi_origin": True,
            "origin_districts": origin_districts,
        }
    else:
        raise AppException(
            detail="Order has no verifiable farmer pickup location.",
            code="PICKUP_LOCATION_UNAVAILABLE",
            status_code=status.HTTP_409_CONFLICT,
        )

    delivery_snapshot: dict[str, Any] | None = None
    instructions = _clean_text(payload.delivery_instructions) or order.logistics_notes

    if payload.delivery_method == "transporter_delivery":
        if payload.address_id is not None:
            saved = db.get(BuyerAddress, payload.address_id)
            if saved is None:
                raise AppException(
                    detail="Saved delivery address not found.",
                    code="ADDRESS_NOT_FOUND",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
            if saved.buyer_id != buyer.id:
                raise AppException(
                    detail="You do not have permission to use another buyer's saved address.",
                    code="FORBIDDEN",
                    status_code=status.HTTP_403_FORBIDDEN,
                )
            delivery_snapshot = {
                "label": saved.label,
                "recipient_name": saved.recipient_name,
                "recipient_phone": saved.recipient_phone,
                "address_line": saved.address_line,
                "locality": saved.locality,
                "city": saved.city,
                "district": saved.district,
                "state": saved.state,
                "postal_code": saved.postal_code,
            }
            if not instructions and saved.delivery_instructions:
                instructions = saved.delivery_instructions
        elif payload.address is not None:
            addr_in = payload.address
            if addr_in.save_to_address_book:
                db.add(
                    BuyerAddress(
                        buyer_id=buyer.id,
                        label=addr_in.label.strip(),
                        recipient_name=addr_in.recipient_name.strip(),
                        recipient_phone=addr_in.recipient_phone.strip(),
                        address_line=addr_in.address_line.strip(),
                        locality=_clean_text(addr_in.locality),
                        city=addr_in.city.strip(),
                        district=addr_in.district.strip(),
                        state=addr_in.state.strip(),
                        postal_code=addr_in.postal_code.strip(),
                        delivery_instructions=_clean_text(addr_in.delivery_instructions),
                        is_default=False,
                    )
                )
            delivery_snapshot = {
                "label": addr_in.label.strip(),
                "recipient_name": addr_in.recipient_name.strip(),
                "recipient_phone": addr_in.recipient_phone.strip(),
                "address_line": addr_in.address_line.strip(),
                "locality": _clean_text(addr_in.locality),
                "city": addr_in.city.strip(),
                "district": addr_in.district.strip(),
                "state": addr_in.state.strip(),
                "postal_code": addr_in.postal_code.strip(),
            }
            if not instructions and addr_in.delivery_instructions:
                instructions = _clean_text(addr_in.delivery_instructions)
        else:
            raise AppException(
                detail="Transporter delivery requires a saved address ID or validated delivery address.",
                code="DELIVERY_ADDRESS_REQUIRED",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
    else:
        delivery_snapshot = {
            "label": "Buyer Direct Pickup",
            "recipient_name": buyer.full_name,
            "recipient_phone": buyer.phone,
            "address_line": f"Pickup at farm gate ({pickup_district}, {pickup_state})",
            "locality": pickup_locality,
            "city": pickup_district,
            "district": order.delivery_district,
            "state": order.delivery_state,
            "postal_code": None,
        }

    initial_status = (
        "requested"
        if payload.delivery_method == "buyer_pickup"
        else "awaiting_transporter"
    )
    del_ref = _next_delivery_reference(db)

    delivery = Delivery(
        delivery_reference=del_ref,
        order_id=order.id,
        buyer_id=buyer.id,
        farmer_id=order.farmer_id,
        transporter_id=None,
        delivery_method=payload.delivery_method,
        status=initial_status,
        is_active_attempt=True,
        pickup_address_snapshot=pickup_snapshot,
        delivery_address_snapshot=delivery_snapshot,
        delivery_instructions=instructions,
        scheduled_pickup_at=pickup_at,
        scheduled_delivery_at=delivery_at,
    )
    try:
        with db.begin_nested():
            db.add(delivery)
            db.flush()
    except IntegrityError as exc:
        raise AppException(
            detail="An active delivery already exists for this order.",
            code="ACTIVE_DELIVERY_ALREADY_EXISTS",
            status_code=status.HTTP_409_CONFLICT,
        ) from exc

    if payload.delivery_method == "buyer_pickup":
        _record_delivery_event(
            db,
            delivery=delivery,
            actor=buyer,
            previous_status=None,
            new_status="requested",
            event_type="pickup_requested",
            note=instructions or "Buyer selected direct pickup.",
        )
    else:
        _record_delivery_event(
            db,
            delivery=delivery,
            actor=buyer,
            previous_status=None,
            new_status="awaiting_transporter",
            event_type="delivery_requested",
            note=instructions or "Buyer requested transporter-assisted delivery.",
        )

    if order.farmer_id is not None:
        _create_notification_once(
            db,
            user_id=order.farmer_id,
            notif_type="delivery_requested",
            title=f"Delivery arranged for {order.order_number}",
            message=(
                f"{buyer.full_name} created a {payload.delivery_method.replace('_', ' ')} "
                f"request ({del_ref}) for {order.crop_name}."
            ),
            reference_id=delivery.id,
        )
    elif pool_row is not None:
        recipients = {pool_row.creator_id} | {a.farmer_id for a in pool_allocs}
        for uid in recipients:
            _create_notification_once(
                db,
                user_id=uid,
                notif_type="delivery_requested",
                title=f"Collective delivery arranged for {order.order_number}",
                message=(
                    f"{buyer.full_name} created a {payload.delivery_method.replace('_', ' ')} "
                    f"request ({del_ref}) for collective pool order {order.order_number}."
                ),
                reference_id=delivery.id,
            )

    db.commit()
    return _to_delivery_detail(_load_hydrated_delivery_or_404(db, delivery.id), current_user=buyer)


def _farmer_can_view_delivery(delivery: Delivery, user_id: UUID) -> bool:
    if delivery.farmer_id == user_id:
        return True
    order = delivery.order
    if order is None or order.pool_id is None:
        return False
    if order.pool is not None and order.pool.creator_id == user_id:
        return True
    return any(a.farmer_id == user_id for a in (order.allocations or []))


def _farmer_can_manage_delivery(db: Session, order: Order, delivery: Delivery, user_id: UUID) -> bool:
    if delivery.farmer_id == user_id:
        return True
    if order.pool_id is not None:
        pool = db.get(GroupPool, order.pool_id)
        if pool is not None and pool.creator_id == user_id:
            return True
    return False


def _assert_delivery_access(delivery: Delivery, user: User) -> None:
    if user.role == "admin":
        return
    if user.role == "buyer" and delivery.buyer_id == user.id:
        return
    if user.role == "farmer" and _farmer_can_view_delivery(delivery, user.id):
        return
    if user.role == "transporter" and delivery.transporter_id == user.id:
        return
    raise AppException(
        detail="You do not have permission to access this delivery.",
        code="FORBIDDEN",
        status_code=status.HTTP_403_FORBIDDEN,
    )


def _list_deliveries_filtered(
    db: Session,
    *,
    conditions: list[Any],
    viewer_role: str,
    status_filter: str | None,
    method_filter: str | None,
    search: str | None,
    page: int,
    page_size: int,
) -> PaginatedResponse[DeliverySummaryResponse]:
    all_conds = list(conditions)
    if status_filter:
        all_conds.append(Delivery.status == status_filter)
    if method_filter:
        all_conds.append(Delivery.delivery_method == method_filter)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        all_conds.append(
            or_(
                Delivery.delivery_reference.ilike(pat),
                Order.order_number.ilike(pat),
                Order.crop_name.ilike(pat),
            )
        )

    total = int(
        db.scalar(
            select(func.count(Delivery.id))
            .select_from(Delivery)
            .join(Order, Delivery.order_id == Order.id)
            .where(*all_conds)
        )
        or 0
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    rows = (
        db.scalars(
            select(Delivery)
            .join(Order, Delivery.order_id == Order.id)
            .options(
                joinedload(Delivery.order),
                joinedload(Delivery.transporter).joinedload(User.transporter_profile),
            )
            .where(*all_conds)
            .order_by(Delivery.created_at.desc(), Delivery.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    return PaginatedResponse[DeliverySummaryResponse](
        items=[_to_delivery_summary(r, viewer_role=viewer_role) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def list_my_deliveries(
    db: Session,
    *,
    buyer: User,
    status_filter: str | None = None,
    method_filter: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 12,
) -> PaginatedResponse[DeliverySummaryResponse]:
    return _list_deliveries_filtered(
        db,
        conditions=[Delivery.buyer_id == buyer.id],
        viewer_role="buyer",
        status_filter=status_filter,
        method_filter=method_filter,
        search=search,
        page=page,
        page_size=page_size,
    )


def get_delivery_detail(db: Session, *, user: User, delivery_id: UUID) -> DeliveryDetailResponse:
    delivery = _load_hydrated_delivery_or_404(db, delivery_id)
    _assert_delivery_access(delivery, user)
    return _to_delivery_detail(delivery, current_user=user)


def get_delivery_history(
    db: Session, *, user: User, delivery_id: UUID
) -> list[DeliveryHistoryResponse]:
    detail = get_delivery_detail(db, user=user, delivery_id=delivery_id)
    return detail.history


def confirm_delivery_receipt(
    db: Session,
    *,
    buyer: User,
    delivery_id: UUID,
    payload: DeliveryActionNoteRequest | None = None,
) -> DeliveryDetailResponse:
    order, delivery, _ = _lock_order_and_delivery_by_id(db, delivery_id)

    if delivery.buyer_id != buyer.id or order.buyer_id != buyer.id:
        raise AppException(
            detail="You do not have permission to confirm receipt for another buyer's delivery.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if delivery.status == "completed":
        raise AppException(
            detail="Delivery receipt has already been confirmed.",
            code="DELIVERY_ALREADY_COMPLETED",
            status_code=status.HTTP_409_CONFLICT,
        )

    expected_prior = "picked_up" if delivery.delivery_method == "buyer_pickup" else "delivered"
    if delivery.status != expected_prior:
        raise AppException(
            detail=f"Delivery receipt requires status '{expected_prior}' (current: '{delivery.status}').",
            code="INVALID_DELIVERY_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )

    note = _clean_text(payload.note if payload else None) or "Buyer confirmed physical delivery receipt."
    ref_code = _clean_text(payload.reference_code if payload else None) or f"RCPT-{delivery.delivery_reference}"
    _record_proof_once(
        db,
        delivery=delivery,
        actor=buyer,
        proof_type="buyer_receipt",
        reference_code=ref_code,
        note=note,
        verification_status="verified",
    )

    prev_status = delivery.status
    now = utc_now()
    delivery.status = "completed"
    delivery.completed_at = now
    db.add(delivery)

    _record_delivery_event(
        db,
        delivery=delivery,
        actor=buyer,
        previous_status=prev_status,
        new_status="completed",
        event_type="buyer_receipt_confirmed",
        note=note,
    )
    _sync_order_status_from_delivery(
        db,
        order=order,
        delivery=delivery,
        actor=buyer,
        target_order_status="completed",
        note=note,
    )

    _create_notification_once(
        db,
        user_id=delivery.farmer_id,
        notif_type="delivery_completed",
        title=f"Delivery {delivery.delivery_reference} completed",
        message=f"{buyer.full_name} confirmed receipt for {order.order_number}.",
        reference_id=delivery.id,
    )
    _create_notification_once(
        db,
        user_id=delivery.transporter_id,
        notif_type="delivery_completed",
        title=f"Delivery {delivery.delivery_reference} completed",
        message=f"Buyer confirmed receipt for {order.order_number}.",
        reference_id=delivery.id,
    )

    db.commit()
    return _to_delivery_detail(_load_hydrated_delivery_or_404(db, delivery.id), current_user=buyer)


def cancel_delivery(
    db: Session,
    *,
    actor: User,
    delivery_id: UUID,
    payload: CancelDeliveryRequest | None = None,
) -> DeliveryDetailResponse:
    order, delivery, _ = _lock_order_and_delivery_by_id(db, delivery_id)

    is_authorized = actor.role == "admin" or (actor.role == "buyer" and delivery.buyer_id == actor.id)
    if not is_authorized:
        raise AppException(
            detail="Only the owning buyer or an admin may cancel a delivery request.",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if delivery.status in TERMINAL_DELIVERY_STATUSES:
        raise AppException(
            detail=f"Delivery is already in terminal status '{delivery.status}'.",
            code="INVALID_DELIVERY_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )

    if delivery.status not in PRE_PICKUP_CANCELLABLE_STATUSES:
        raise AppException(
            detail=f"Cannot cancel delivery after pickup/dispatch (current status: '{delivery.status}').",
            code="DELIVERY_CANCELLATION_NOT_ALLOWED",
            status_code=status.HTTP_409_CONFLICT,
        )

    prev = delivery.status
    reason = _clean_text(payload.reason if payload else None) or "Cancelled before pickup."
    delivery.status = "cancelled"
    delivery.is_active_attempt = False
    delivery.cancelled_at = utc_now()
    delivery.cancellation_reason = reason
    db.add(delivery)

    _record_delivery_event(
        db,
        delivery=delivery,
        actor=actor,
        previous_status=prev,
        new_status="cancelled",
        event_type="delivery_cancelled",
        note=reason,
    )

    _create_notification_once(
        db,
        user_id=delivery.farmer_id,
        notif_type="delivery_cancelled",
        title=f"Delivery {delivery.delivery_reference} cancelled",
        message=f"Delivery request for {order.order_number} was cancelled: {reason}",
        reference_id=delivery.id,
    )
    _create_notification_once(
        db,
        user_id=delivery.transporter_id,
        notif_type="delivery_cancelled",
        title=f"Assignment {delivery.delivery_reference} cancelled",
        message=f"Assigned delivery for {order.order_number} was cancelled.",
        reference_id=delivery.id,
    )
    if actor.id != delivery.buyer_id:
        _create_notification_once(
            db,
            user_id=delivery.buyer_id,
            notif_type="delivery_cancelled",
            title=f"Delivery {delivery.delivery_reference} cancelled",
            message=reason,
            reference_id=delivery.id,
        )

    db.commit()
    return _to_delivery_detail(_load_hydrated_delivery_or_404(db, delivery.id), current_user=actor)


def cancel_active_delivery_with_order(db: Session, *, order: Order, actor: User, reason: str | None) -> None:
    """Called cleanly under lock by `order_service.cancel_order` when a pre-pickup order cancels."""
    active_deliveries = list(
        db.scalars(
            select(Delivery)
            .where(Delivery.order_id == order.id, Delivery.is_active_attempt.is_(True))
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()
    )
    for delivery in active_deliveries:
        if delivery.status in PRE_PICKUP_CANCELLABLE_STATUSES:
            prev = delivery.status
            delivery.status = "cancelled"
            delivery.is_active_attempt = False
            delivery.cancelled_at = utc_now()
            delivery.cancellation_reason = _clean_text(reason) or "Parent order cancelled."
            db.add(delivery)
            _record_delivery_event(
                db,
                delivery=delivery,
                actor=actor,
                previous_status=prev,
                new_status="cancelled",
                event_type="order_cancelled",
                note=delivery.cancellation_reason,
            )


def update_delivery_schedule(
    db: Session,
    *,
    actor: User,
    delivery_id: UUID,
    payload: DeliveryScheduleRequest,
) -> DeliveryDetailResponse:
    order, delivery, _ = _lock_order_and_delivery_by_id(db, delivery_id)

    is_authorized = (
        actor.role == "admin"
        or (actor.role == "buyer" and delivery.buyer_id == actor.id)
        or (actor.role == "farmer" and _farmer_can_manage_delivery(db, order, delivery, actor.id))
        or (actor.role == "transporter" and delivery.transporter_id == actor.id)
    )
    if not is_authorized:
        raise AppException("Forbidden.", "FORBIDDEN", status.HTTP_403_FORBIDDEN)

    if delivery.status in ("picked_up", "in_transit", "delivery_attempted", "delivered", "completed", "cancelled", "failed"):
        raise AppException(
            detail=f"Cannot reschedule delivery once status is '{delivery.status}'.",
            code="INVALID_DELIVERY_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )

    pickup_at, delivery_at = _validate_schedule_window(
        payload.scheduled_pickup_at, payload.scheduled_delivery_at
    )
    if delivery.transporter_id and pickup_at is not None:
        _check_transporter_schedule_conflict(
            db,
            transporter_id=delivery.transporter_id,
            target_pickup_at=pickup_at,
            exclude_delivery_id=delivery.id,
        )

    prev = delivery.status
    delivery.scheduled_pickup_at = pickup_at
    delivery.scheduled_delivery_at = delivery_at
    if delivery.delivery_method == "transporter_delivery" and delivery.status == "assigned":
        delivery.status = "pickup_scheduled"
    db.add(delivery)

    _record_delivery_event(
        db,
        delivery=delivery,
        actor=actor,
        previous_status=prev,
        new_status=delivery.status,
        event_type="schedule_updated",
        note=_clean_text(payload.note) or "Pickup/delivery schedule updated.",
    )

    for uid in {delivery.buyer_id, delivery.farmer_id, delivery.transporter_id}:
        if uid and uid != actor.id:
            _create_notification_once(
                db,
                user_id=uid,
                notif_type=f"delivery_schedule_{int((pickup_at or utc_now()).timestamp())}",
                title=f"Schedule updated for {delivery.delivery_reference}",
                message=f"Pickup/delivery schedule updated on order {order.order_number}.",
                reference_id=delivery.id,
            )

    db.commit()
    return _to_delivery_detail(_load_hydrated_delivery_or_404(db, delivery.id), current_user=actor)


# ---------------------------------------------------------------------------
# Farmer Dispatch & Pickup Handover Actions
# ---------------------------------------------------------------------------


def list_farmer_deliveries(
    db: Session,
    *,
    farmer: User,
    status_filter: str | None = None,
    method_filter: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 12,
) -> PaginatedResponse[DeliverySummaryResponse]:
    alloc_order_ids = select(GroupOrderAllocation.order_id).where(
        GroupOrderAllocation.farmer_id == farmer.id
    )
    creator_pool_ids = select(GroupPool.id).where(GroupPool.creator_id == farmer.id)
    return _list_deliveries_filtered(
        db,
        conditions=[
            or_(
                Delivery.farmer_id == farmer.id,
                Order.id.in_(alloc_order_ids),
                Order.pool_id.in_(creator_pool_ids),
            )
        ],
        viewer_role="farmer",
        status_filter=status_filter,
        method_filter=method_filter,
        search=search,
        page=page,
        page_size=page_size,
    )


def mark_delivery_ready_by_farmer(
    db: Session,
    *,
    farmer: User,
    delivery_id: UUID,
    payload: DeliveryActionNoteRequest | None = None,
) -> DeliveryDetailResponse:
    order, delivery, _ = _lock_order_and_delivery_by_id(db, delivery_id)

    if not _farmer_can_manage_delivery(db, order, delivery, farmer.id):
        raise AppException("Forbidden.", "FORBIDDEN", status.HTTP_403_FORBIDDEN)

    allowed = (
        {"requested"}
        if delivery.delivery_method == "buyer_pickup"
        else {"assigned", "pickup_scheduled", "awaiting_transporter"}
    )
    if delivery.status not in allowed:
        raise AppException(
            detail=f"Cannot mark produce ready from status '{delivery.status}'.",
            code="INVALID_DELIVERY_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )

    prev = delivery.status
    note = _clean_text(payload.note if payload else None) or "Produce graded, bagged, and ready for pickup."
    delivery.status = "ready_for_pickup"
    delivery.farmer_ready_at = utc_now()
    db.add(delivery)

    _record_delivery_event(
        db,
        delivery=delivery,
        actor=farmer,
        previous_status=prev,
        new_status="ready_for_pickup",
        event_type="farmer_marked_ready",
        note=note,
    )
    _sync_order_status_from_delivery(
        db,
        order=order,
        delivery=delivery,
        actor=farmer,
        target_order_status="ready_for_pickup",
        note=note,
    )

    _create_notification_once(
        db,
        user_id=delivery.buyer_id,
        notif_type="delivery_ready",
        title=f"Produce ready for pickup ({delivery.delivery_reference})",
        message=f"{farmer.full_name} marked {order.crop_name} ({order.order_number}) ready for pickup.",
        reference_id=delivery.id,
    )
    _create_notification_once(
        db,
        user_id=delivery.transporter_id,
        notif_type="delivery_ready",
        title=f"Pickup ready: {delivery.delivery_reference}",
        message=f"Farm lot for {order.order_number} is ready for pickup.",
        reference_id=delivery.id,
    )

    db.commit()
    return _to_delivery_detail(_load_hydrated_delivery_or_404(db, delivery.id), current_user=farmer)


def record_farmer_handover(
    db: Session,
    *,
    farmer: User,
    delivery_id: UUID,
    payload: DeliveryActionNoteRequest | None = None,
) -> DeliveryDetailResponse:
    order, delivery, _ = _lock_order_and_delivery_by_id(db, delivery_id)

    if not _farmer_can_manage_delivery(db, order, delivery, farmer.id):
        raise AppException("Forbidden.", "FORBIDDEN", status.HTTP_403_FORBIDDEN)

    if delivery.status != "ready_for_pickup":
        raise AppException(
            detail=f"Handover requires delivery status 'ready_for_pickup' (current: '{delivery.status}').",
            code="INVALID_DELIVERY_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )

    note = _clean_text(payload.note if payload else None) or "Farmer recorded physical produce handover."
    ref_code = _clean_text(payload.reference_code if payload else None) or f"HO-{delivery.delivery_reference}"
    proof_type = (
        "pickup_handover"
        if delivery.delivery_method == "buyer_pickup"
        else "farmer_handover"
    )
    _record_proof_once(
        db,
        delivery=delivery,
        actor=farmer,
        proof_type=proof_type,
        reference_code=ref_code,
        note=note,
        verification_status="recorded",
    )

    prev = delivery.status
    if delivery.delivery_method == "buyer_pickup":
        delivery.status = "picked_up"
        delivery.pickup_confirmed_at = utc_now()
        db.add(delivery)
        _sync_order_status_from_delivery(
            db,
            order=order,
            delivery=delivery,
            actor=farmer,
            target_order_status="delivered",
            note="Buyer pickup handover completed; awaiting buyer confirmation.",
        )

    _record_delivery_event(
        db,
        delivery=delivery,
        actor=farmer,
        previous_status=prev,
        new_status=delivery.status,
        event_type="farmer_handover_recorded",
        note=note,
    )

    _create_notification_once(
        db,
        user_id=delivery.buyer_id,
        notif_type="delivery_handover",
        title=f"Handover recorded ({delivery.delivery_reference})",
        message=f"Farmer recorded produce handover for {order.order_number}.",
        reference_id=delivery.id,
    )
    _create_notification_once(
        db,
        user_id=delivery.transporter_id,
        notif_type="delivery_handover",
        title=f"Farmer handover ready ({delivery.delivery_reference})",
        message=f"Farmer confirmed handover for {order.order_number}.",
        reference_id=delivery.id,
    )

    db.commit()
    return _to_delivery_detail(_load_hydrated_delivery_or_404(db, delivery.id), current_user=farmer)


# ---------------------------------------------------------------------------
# Transporter Portal Workflows (Assigned Only)
# ---------------------------------------------------------------------------


def list_transporter_deliveries(
    db: Session,
    *,
    transporter: User,
    status_filter: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 12,
) -> PaginatedResponse[DeliverySummaryResponse]:
    return _list_deliveries_filtered(
        db,
        conditions=[Delivery.transporter_id == transporter.id],
        viewer_role="transporter",
        status_filter=status_filter,
        method_filter=None,
        search=search,
        page=page,
        page_size=page_size,
    )


def update_transporter_availability(
    db: Session,
    *,
    transporter: User,
    availability_status: TransporterAvailability,
) -> TransporterSummaryResponse:
    tp = db.get(TransporterProfile, transporter.id)
    if tp is None:
        raise AppException("Transporter profile not found.", "TRANSPORTER_NOT_FOUND", status.HTTP_404_NOT_FOUND)
    tp.availability_status = availability_status
    db.add(tp)
    db.commit()
    db.refresh(tp)
    return _to_transporter_summary(transporter, tp)


def acknowledge_transporter_assignment(
    db: Session,
    *,
    transporter: User,
    delivery_id: UUID,
    payload: DeliveryActionNoteRequest | None = None,
) -> DeliveryDetailResponse:
    order, delivery, _ = _lock_order_and_delivery_by_id(db, delivery_id)
    if delivery.transporter_id != transporter.id:
        raise AppException("Forbidden.", "FORBIDDEN", status.HTTP_403_FORBIDDEN)
    if delivery.status not in ("assigned", "pickup_scheduled", "ready_for_pickup"):
        raise AppException(
            detail=f"Cannot acknowledge delivery in status '{delivery.status}'.",
            code="INVALID_DELIVERY_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )

    if delivery.transporter_acknowledged_at is None:
        delivery.transporter_acknowledged_at = utc_now()
        db.add(delivery)
        _record_delivery_event(
            db,
            delivery=delivery,
            actor=transporter,
            previous_status=delivery.status,
            new_status=delivery.status,
            event_type="transporter_acknowledged",
            note=_clean_text(payload.note if payload else None) or "Transporter acknowledged assignment.",
        )
        _create_notification_once(
            db,
            user_id=delivery.farmer_id,
            notif_type="delivery_acknowledged",
            title=f"Transporter acknowledged {delivery.delivery_reference}",
            message=f"{transporter.full_name} accepted the transport assignment for {order.order_number}.",
            reference_id=delivery.id,
        )
        db.commit()

    return _to_delivery_detail(_load_hydrated_delivery_or_404(db, delivery.id), current_user=transporter)


def confirm_transporter_pickup(
    db: Session,
    *,
    transporter: User,
    delivery_id: UUID,
    payload: DeliveryActionNoteRequest | None = None,
) -> DeliveryDetailResponse:
    order, delivery, _ = _lock_order_and_delivery_by_id(db, delivery_id)
    if delivery.transporter_id != transporter.id:
        raise AppException("Forbidden.", "FORBIDDEN", status.HTTP_403_FORBIDDEN)
    if delivery.status == "picked_up":
        raise AppException(
            detail="Pickup has already been confirmed for this delivery.",
            code="DUPLICATE_DELIVERY_PROOF",
            status_code=status.HTTP_409_CONFLICT,
        )
    if delivery.status != "ready_for_pickup":
        raise AppException(
            detail=f"Pickup confirmation requires status 'ready_for_pickup' (current: '{delivery.status}').",
            code="INVALID_DELIVERY_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )

    note = _clean_text(payload.note if payload else None) or "Transporter verified load & confirmed pickup."
    ref_code = _clean_text(payload.reference_code if payload else None) or f"PU-{delivery.delivery_reference}"
    _record_proof_once(
        db,
        delivery=delivery,
        actor=transporter,
        proof_type="transporter_pickup",
        reference_code=ref_code,
        note=note,
        verification_status="verified",
    )

    prev = delivery.status
    delivery.status = "picked_up"
    delivery.pickup_confirmed_at = utc_now()
    if delivery.transporter_acknowledged_at is None:
        delivery.transporter_acknowledged_at = delivery.pickup_confirmed_at
    db.add(delivery)

    _record_delivery_event(
        db,
        delivery=delivery,
        actor=transporter,
        previous_status=prev,
        new_status="picked_up",
        event_type="transporter_pickup_confirmed",
        note=note,
    )
    _sync_order_status_from_delivery(
        db,
        order=order,
        delivery=delivery,
        actor=transporter,
        target_order_status="ready_for_pickup",
        note="Pickup confirmed by transporter.",
    )

    for uid in (delivery.buyer_id, delivery.farmer_id):
        _create_notification_once(
            db,
            user_id=uid,
            notif_type="delivery_picked_up",
            title=f"Produce picked up ({delivery.delivery_reference})",
            message=f"Transporter picked up {order.crop_name} for {order.order_number}.",
            reference_id=delivery.id,
        )

    db.commit()
    return _to_delivery_detail(_load_hydrated_delivery_or_404(db, delivery.id), current_user=transporter)


def mark_transporter_in_transit(
    db: Session,
    *,
    transporter: User,
    delivery_id: UUID,
    payload: DeliveryActionNoteRequest | None = None,
) -> DeliveryDetailResponse:
    order, delivery, _ = _lock_order_and_delivery_by_id(db, delivery_id)
    if delivery.transporter_id != transporter.id:
        raise AppException("Forbidden.", "FORBIDDEN", status.HTTP_403_FORBIDDEN)
    if delivery.status not in ("picked_up", "delivery_attempted"):
        raise AppException(
            detail=f"In-transit transition requires 'picked_up' or 'delivery_attempted' (current: '{delivery.status}').",
            code="INVALID_DELIVERY_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )

    prev = delivery.status
    note = _clean_text(payload.note if payload else None) or "Shipment in transit to destination."
    delivery.status = "in_transit"
    if delivery.dispatched_at is None:
        delivery.dispatched_at = utc_now()
    db.add(delivery)

    _record_delivery_event(
        db,
        delivery=delivery,
        actor=transporter,
        previous_status=prev,
        new_status="in_transit",
        event_type="in_transit",
        note=note,
    )
    _sync_order_status_from_delivery(
        db,
        order=order,
        delivery=delivery,
        actor=transporter,
        target_order_status="dispatched",
        note=note,
    )

    for uid in (delivery.buyer_id, delivery.farmer_id):
        _create_notification_once(
            db,
            user_id=uid,
            notif_type="delivery_in_transit",
            title=f"Shipment in transit ({delivery.delivery_reference})",
            message=f"{order.crop_name} ({order.order_number}) is in transit.",
            reference_id=delivery.id,
        )

    db.commit()
    return _to_delivery_detail(_load_hydrated_delivery_or_404(db, delivery.id), current_user=transporter)


def record_transporter_delivery_attempt(
    db: Session,
    *,
    transporter: User,
    delivery_id: UUID,
    payload: DeliveryAttemptRequest,
) -> DeliveryDetailResponse:
    order, delivery, _ = _lock_order_and_delivery_by_id(db, delivery_id)
    if delivery.transporter_id != transporter.id:
        raise AppException("Forbidden.", "FORBIDDEN", status.HTTP_403_FORBIDDEN)
    if delivery.status not in ("in_transit", "delivery_attempted"):
        raise AppException(
            detail=f"Delivery attempt requires 'in_transit' or 'delivery_attempted' (current: '{delivery.status}').",
            code="INVALID_DELIVERY_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )

    prev = delivery.status
    now = utc_now()
    note = payload.note.strip()
    delivery.last_attempt_at = now
    if payload.outcome == "permanently_failed":
        delivery.status = "failed"
        delivery.failed_at = now
        delivery.failure_reason = note
        delivery.is_active_attempt = False
        notif_type = "delivery_failed"
        notif_title = f"Delivery failed ({delivery.delivery_reference})"
        event_type = "delivery_failed"
    else:
        delivery.status = "delivery_attempted"
        notif_type = "delivery_attempted"
        notif_title = f"Delivery attempted ({delivery.delivery_reference})"
        event_type = "delivery_attempted"

    db.add(delivery)
    _record_delivery_event(
        db,
        delivery=delivery,
        actor=transporter,
        previous_status=prev,
        new_status=delivery.status,
        event_type=event_type,
        note=note,
    )
    # Note: Failed delivery does NOT automatically cancel the parent Order!
    for uid in (delivery.buyer_id, delivery.farmer_id):
        _create_notification_once(
            db,
            user_id=uid,
            notif_type=notif_type,
            title=notif_title,
            message=f"{order.order_number}: {note}",
            reference_id=delivery.id,
        )

    db.commit()
    return _to_delivery_detail(_load_hydrated_delivery_or_404(db, delivery.id), current_user=transporter)


def submit_transporter_delivery_proof(
    db: Session,
    *,
    transporter: User,
    delivery_id: UUID,
    payload: DeliveryProofSubmitRequest,
) -> DeliveryDetailResponse:
    order, delivery, _ = _lock_order_and_delivery_by_id(db, delivery_id)
    if delivery.transporter_id != transporter.id:
        raise AppException("Forbidden.", "FORBIDDEN", status.HTTP_403_FORBIDDEN)
    if delivery.status in ("delivered", "completed"):
        raise AppException(
            detail="Delivery proof has already been submitted.",
            code="DUPLICATE_DELIVERY_PROOF",
            status_code=status.HTTP_409_CONFLICT,
        )
    if delivery.status not in ("in_transit", "delivery_attempted"):
        raise AppException(
            detail=f"Proof submission requires 'in_transit' or 'delivery_attempted' (current: '{delivery.status}').",
            code="INVALID_DELIVERY_TRANSITION",
            status_code=status.HTTP_409_CONFLICT,
        )

    _record_proof_once(
        db,
        delivery=delivery,
        actor=transporter,
        proof_type="delivery_proof",
        reference_code=payload.reference_code,
        storage_reference=payload.storage_reference,
        note=payload.note,
        verification_status="recorded",
    )

    prev = delivery.status
    delivery.status = "delivered"
    delivery.delivered_at = utc_now()
    db.add(delivery)

    note = _clean_text(payload.note) or f"Delivered with proof ref {payload.reference_code.strip()}."
    _record_delivery_event(
        db,
        delivery=delivery,
        actor=transporter,
        previous_status=prev,
        new_status="delivered",
        event_type="delivery_proof_submitted",
        note=note,
    )
    _sync_order_status_from_delivery(
        db,
        order=order,
        delivery=delivery,
        actor=transporter,
        target_order_status="delivered",
        note="Transporter submitted delivery proof; awaiting buyer receipt confirmation.",
    )

    for uid in (delivery.buyer_id, delivery.farmer_id):
        _create_notification_once(
            db,
            user_id=uid,
            notif_type="delivery_delivered",
            title=f"Delivered — confirm receipt ({delivery.delivery_reference})",
            message=f"Transporter marked {order.order_number} delivered (Ref: {payload.reference_code.strip()}).",
            reference_id=delivery.id,
        )

    db.commit()
    return _to_delivery_detail(_load_hydrated_delivery_or_404(db, delivery.id), current_user=transporter)


# ---------------------------------------------------------------------------
# Admin Transporter Management, Assignment & Logistics Dashboard
# ---------------------------------------------------------------------------


def _to_transporter_summary(user: User, tp: TransporterProfile) -> TransporterSummaryResponse:
    return TransporterSummaryResponse(
        user_id=tp.user_id,
        display_name=tp.display_name,
        phone_number=tp.phone_number,
        email=user.email,
        transport_business_name=tp.transport_business_name,
        vehicle_type=tp.vehicle_type,  # type: ignore[arg-type]
        vehicle_registration_ref=tp.vehicle_registration_ref,
        service_regions=list(tp.service_regions or []),
        availability_status=tp.availability_status,  # type: ignore[arg-type]
        account_status=tp.account_status,  # type: ignore[arg-type]
        state=user.state,
        district=user.district,
        is_active=user.is_active,
        verified_at=tp.verified_at,
        created_at=tp.created_at,
    )


def admin_create_transporter(
    db: Session,
    *,
    admin: User,
    payload: AdminCreateTransporterRequest,
) -> TransporterSummaryResponse:
    if db.scalar(select(User.id).where(User.phone == payload.phone)) is not None:
        raise AppException(
            detail="An account with this phone number already exists.",
            code="PHONE_ALREADY_REGISTERED",
            status_code=status.HTTP_409_CONFLICT,
        )
    if payload.email and db.scalar(select(User.id).where(User.email == str(payload.email))) is not None:
        raise AppException(
            detail="An account with this email already exists.",
            code="EMAIL_ALREADY_REGISTERED",
            status_code=status.HTTP_409_CONFLICT,
        )

    is_active_now = payload.activate_immediately
    account_status = "active" if is_active_now else "pending_verification"
    user = User(
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip(),
        email=str(payload.email) if payload.email else None,
        password_hash=hash_password(payload.password),
        role="transporter",
        preferred_language="en",
        state=payload.state.strip(),
        district=payload.district.strip(),
        village_or_city=_clean_text(payload.village_or_city),
        verification_status="verified" if is_active_now else "pending",
        is_active=is_active_now,
    )
    db.add(user)
    db.flush()

    regions = [r.strip() for r in payload.service_regions if r and r.strip()]
    if not regions:
        regions = [payload.district.strip(), payload.state.strip()]

    tp = TransporterProfile(
        user_id=user.id,
        display_name=payload.full_name.strip(),
        phone_number=payload.phone.strip(),
        transport_business_name=payload.transport_business_name.strip(),
        vehicle_type=payload.vehicle_type,
        vehicle_registration_ref=payload.vehicle_registration_ref.strip().upper(),
        service_regions=regions,
        availability_status=payload.availability_status,
        account_status=account_status,
        verified_at=utc_now() if is_active_now else None,
    )
    db.add(tp)
    audit_service.record_admin_audit(
        db,
        admin_id=admin.id,
        action="create_transporter",
        target_type="transporter",
        target_id=user.id,
        details={
            "account_status": account_status,
            "vehicle_type": payload.vehicle_type,
            "regions": regions,
        },
    )
    db.commit()
    db.refresh(user)
    db.refresh(tp)
    return _to_transporter_summary(user, tp)


def admin_list_transporters(
    db: Session,
    *,
    account_status: str | None = None,
    region: str | None = None,
) -> list[TransporterSummaryResponse]:
    conditions: list[Any] = [User.role == "transporter"]
    if account_status:
        conditions.append(TransporterProfile.account_status == account_status)

    rows = db.execute(
        select(User, TransporterProfile)
        .join(TransporterProfile, TransporterProfile.user_id == User.id)
        .where(*conditions)
        .order_by(TransporterProfile.created_at.desc())
    ).all()

    results = [_to_transporter_summary(u, tp) for u, tp in rows]
    if region and region.strip():
        needle = region.strip().lower()
        results = [
            r
            for r in results
            if needle in r.district.lower()
            or needle in r.state.lower()
            or any(needle in sr.lower() for sr in r.service_regions)
        ]
    return results


def admin_update_transporter_status(
    db: Session,
    *,
    admin: User,
    transporter_id: UUID,
    payload: AdminUpdateTransporterStatusRequest,
) -> TransporterSummaryResponse:
    user = db.get(User, transporter_id)
    tp = db.get(TransporterProfile, transporter_id)
    if user is None or tp is None or user.role != "transporter":
        raise AppException("Transporter not found.", "TRANSPORTER_NOT_FOUND", status.HTTP_404_NOT_FOUND)

    prev_status = tp.account_status
    tp.account_status = payload.account_status
    if payload.availability_status is not None:
        tp.availability_status = payload.availability_status

    if payload.account_status == "active":
        user.verification_status = "verified"
        user.is_active = True
        if tp.verified_at is None:
            tp.verified_at = utc_now()
    elif payload.account_status in ("suspended", "inactive"):
        user.is_active = False
        if payload.account_status == "suspended":
            user.verification_status = "rejected"
            auth_service.revoke_all_user_refresh_tokens(db, user.id)
    else:
        user.verification_status = "pending"
        user.is_active = False

    db.add(user)
    db.add(tp)
    audit_service.record_admin_audit(
        db,
        admin_id=admin.id,
        action="update_transporter_status",
        target_type="transporter",
        target_id=user.id,
        details={
            "previous_status": prev_status,
            "new_status": payload.account_status,
            "note": _clean_text(payload.note),
        },
    )
    db.commit()
    db.refresh(user)
    db.refresh(tp)
    return _to_transporter_summary(user, tp)


def _transporter_serves_delivery_regions(tp: TransporterProfile, delivery: Delivery) -> bool:
    regions = [r.strip().lower() for r in (tp.service_regions or []) if r and r.strip()]
    if not regions:
        return True
    p_dist = str(delivery.pickup_address_snapshot.get("district") or "").lower()
    p_state = str(delivery.pickup_address_snapshot.get("state") or "").lower()
    d_dist = str((delivery.delivery_address_snapshot or {}).get("district") or "").lower()
    d_state = str((delivery.delivery_address_snapshot or {}).get("state") or "").lower()
    candidates = {c for c in (p_dist, p_state, d_dist, d_state) if c}
    for reg in regions:
        for cand in candidates:
            if reg in cand or cand in reg:
                return True
    return False


def _check_transporter_schedule_conflict(
    db: Session,
    *,
    transporter_id: UUID,
    target_pickup_at: datetime,
    exclude_delivery_id: UUID,
) -> None:
    window_start = target_pickup_at - timedelta(hours=2)
    window_end = target_pickup_at + timedelta(hours=2)
    conflict_id = db.scalar(
        select(Delivery.id).where(
            Delivery.transporter_id == transporter_id,
            Delivery.id != exclude_delivery_id,
            Delivery.is_active_attempt.is_(True),
            Delivery.status.notin_(list(TERMINAL_DELIVERY_STATUSES)),
            Delivery.scheduled_pickup_at.is_not(None),
            Delivery.scheduled_pickup_at >= window_start,
            Delivery.scheduled_pickup_at <= window_end,
        )
    )
    if conflict_id is not None:
        raise AppException(
            detail="Transporter already has an overlapping scheduled pickup within a 2-hour window.",
            code="TRANSPORTER_SCHEDULE_CONFLICT",
            status_code=status.HTTP_409_CONFLICT,
        )


def _assign_transporter_core(
    db: Session,
    *,
    admin: User,
    delivery_id: UUID,
    payload: AdminAssignTransporterRequest,
    is_reassignment: bool,
) -> DeliveryDetailResponse:
    order, delivery, _ = _lock_order_and_delivery_by_id(db, delivery_id)

    if delivery.delivery_method != "transporter_delivery":
        raise AppException(
            detail="Transporters can only be assigned to transporter-assisted deliveries.",
            code="INVALID_DELIVERY_METHOD",
            status_code=status.HTTP_409_CONFLICT,
        )

    if not is_reassignment:
        if delivery.transporter_id is not None or delivery.status not in ("awaiting_transporter", "requested"):
            raise AppException(
                detail=f"Delivery cannot be assigned in status '{delivery.status}'. Use reassignment if replacing an existing transporter.",
                code="INVALID_DELIVERY_TRANSITION",
                status_code=status.HTTP_409_CONFLICT,
            )
    else:
        if delivery.transporter_id is None or delivery.status not in REASSIGNABLE_STATUSES:
            raise AppException(
                detail=f"Delivery cannot be reassigned from status '{delivery.status}'.",
                code="INVALID_DELIVERY_TRANSITION",
                status_code=status.HTTP_409_CONFLICT,
            )

    t_user = db.scalar(
        select(User)
        .where(User.id == payload.transporter_id)
        .with_for_update()
    )
    tp = db.scalar(
        select(TransporterProfile)
        .where(TransporterProfile.user_id == payload.transporter_id)
        .with_for_update()
    )
    if t_user is None or tp is None or t_user.role != "transporter":
        raise AppException("Transporter not found.", "TRANSPORTER_NOT_FOUND", status.HTTP_404_NOT_FOUND)

    if tp.account_status != "active" or not t_user.is_active or t_user.verification_status != "verified":
        raise AppException(
            detail=f"Transporter cannot be assigned (account_status='{tp.account_status}').",
            code="TRANSPORTER_NOT_ELIGIBLE",
            status_code=status.HTTP_409_CONFLICT,
        )

    if not _transporter_serves_delivery_regions(tp, delivery):
        raise AppException(
            detail="Transporter service regions do not cover pickup or delivery location.",
            code="TRANSPORTER_REGION_MISMATCH",
            status_code=status.HTTP_409_CONFLICT,
        )

    pickup_at, delivery_at = _validate_schedule_window(
        payload.scheduled_pickup_at or delivery.scheduled_pickup_at,
        payload.scheduled_delivery_at or delivery.scheduled_delivery_at,
    )
    if pickup_at is not None:
        _check_transporter_schedule_conflict(
            db,
            transporter_id=t_user.id,
            target_pickup_at=pickup_at,
            exclude_delivery_id=delivery.id,
        )

    prev_transporter_id = delivery.transporter_id
    prev_status = delivery.status

    delivery.transporter_id = t_user.id
    delivery.transporter_acknowledged_at = None
    if pickup_at is not None:
        delivery.scheduled_pickup_at = pickup_at
    if delivery_at is not None:
        delivery.scheduled_delivery_at = delivery_at

    if not is_reassignment:
        delivery.status = "pickup_scheduled" if pickup_at is not None else "assigned"
    elif delivery.status == "assigned" and pickup_at is not None:
        delivery.status = "pickup_scheduled"

    db.add(delivery)
    note = _clean_text(payload.note) or (
        f"Reassigned transporter to {tp.display_name} ({tp.vehicle_registration_ref})."
        if is_reassignment
        else f"Assigned transporter {tp.display_name} ({tp.vehicle_registration_ref})."
    )
    _record_delivery_event(
        db,
        delivery=delivery,
        actor=admin,
        previous_status=prev_status,
        new_status=delivery.status,
        event_type="transporter_reassigned" if is_reassignment else "transporter_assigned",
        note=note,
    )

    notif_prefix = "delivery_reassigned" if is_reassignment else "delivery_assigned"
    _create_notification_once(
        db,
        user_id=t_user.id,
        notif_type=f"{notif_prefix}_{str(t_user.id)[:8]}",
        title=f"New delivery assigned ({delivery.delivery_reference})",
        message=f"You have been assigned order {order.order_number} ({order.crop_name}).",
        reference_id=delivery.id,
    )
    _create_notification_once(
        db,
        user_id=delivery.buyer_id,
        notif_type=f"{notif_prefix}_{str(t_user.id)[:8]}",
        title=f"Transporter assigned for {delivery.delivery_reference}",
        message=f"{tp.display_name} ({tp.transport_business_name}) assigned for {order.order_number}.",
        reference_id=delivery.id,
    )
    _create_notification_once(
        db,
        user_id=delivery.farmer_id,
        notif_type=f"{notif_prefix}_{str(t_user.id)[:8]}",
        title=f"Transporter assigned for {delivery.delivery_reference}",
        message=f"{tp.display_name} ({tp.vehicle_registration_ref}) will pick up {order.order_number}.",
        reference_id=delivery.id,
    )
    if is_reassignment and prev_transporter_id and prev_transporter_id != t_user.id:
        _create_notification_once(
            db,
            user_id=prev_transporter_id,
            notif_type=f"delivery_unassigned_{str(prev_transporter_id)[:8]}",
            title=f"Reassigned delivery ({delivery.delivery_reference})",
            message=f"Admin reassigned order {order.order_number} to another transporter.",
            reference_id=delivery.id,
        )

    audit_service.record_admin_audit(
        db,
        admin_id=admin.id,
        action="reassign_transporter" if is_reassignment else "assign_transporter",
        target_type="delivery",
        target_id=delivery.id,
        details={
            "transporter_id": str(t_user.id),
            "previous_transporter_id": str(prev_transporter_id) if prev_transporter_id else None,
            "new_status": delivery.status,
        },
    )
    db.commit()
    return _to_delivery_detail(_load_hydrated_delivery_or_404(db, delivery.id), current_user=admin)


def admin_assign_transporter(
    db: Session,
    *,
    admin: User,
    delivery_id: UUID,
    payload: AdminAssignTransporterRequest,
) -> DeliveryDetailResponse:
    return _assign_transporter_core(
        db, admin=admin, delivery_id=delivery_id, payload=payload, is_reassignment=False
    )


def admin_reassign_transporter(
    db: Session,
    *,
    admin: User,
    delivery_id: UUID,
    payload: AdminAssignTransporterRequest,
) -> DeliveryDetailResponse:
    return _assign_transporter_core(
        db, admin=admin, delivery_id=delivery_id, payload=payload, is_reassignment=True
    )


def admin_list_deliveries(
    db: Session,
    *,
    status_filter: str | None = None,
    method_filter: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 12,
) -> PaginatedResponse[DeliverySummaryResponse]:
    return _list_deliveries_filtered(
        db,
        conditions=[],
        viewer_role="admin",
        status_filter=status_filter,
        method_filter=method_filter,
        search=search,
        page=page,
        page_size=page_size,
    )


def admin_logistics_dashboard(db: Session) -> AdminLogisticsDashboardResponse:
    total_deliveries = int(db.scalar(select(func.count(Delivery.id))) or 0)
    pending_assignment = int(
        db.scalar(
            select(func.count(Delivery.id)).where(
                Delivery.delivery_method == "transporter_delivery",
                Delivery.status == "awaiting_transporter",
            )
        )
        or 0
    )
    assigned_deliveries = int(
        db.scalar(
            select(func.count(Delivery.id)).where(
                Delivery.status.in_(["assigned", "pickup_scheduled", "ready_for_pickup"])
            )
        )
        or 0
    )
    in_transit_deliveries = int(
        db.scalar(
            select(func.count(Delivery.id)).where(
                Delivery.status.in_(["picked_up", "in_transit", "delivery_attempted", "delivered"])
            )
        )
        or 0
    )
    completed_deliveries = int(
        db.scalar(select(func.count(Delivery.id)).where(Delivery.status == "completed")) or 0
    )
    failed_deliveries = int(
        db.scalar(select(func.count(Delivery.id)).where(Delivery.status == "failed")) or 0
    )
    active_transporters = int(
        db.scalar(
            select(func.count(TransporterProfile.user_id)).where(
                TransporterProfile.account_status == "active"
            )
        )
        or 0
    )
    pending_transporter_verification = int(
        db.scalar(
            select(func.count(TransporterProfile.user_id)).where(
                TransporterProfile.account_status == "pending_verification"
            )
        )
        or 0
    )
    return AdminLogisticsDashboardResponse(
        total_deliveries=total_deliveries,
        pending_assignment=pending_assignment,
        assigned_deliveries=assigned_deliveries,
        in_transit_deliveries=in_transit_deliveries,
        completed_deliveries=completed_deliveries,
        failed_deliveries=failed_deliveries,
        active_transporters=active_transporters,
        pending_transporter_verification=pending_transporter_verification,
    )
