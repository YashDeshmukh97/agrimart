import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import (
    Base,
    CreatedAtMixin,
    JSONBType,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)

if TYPE_CHECKING:
    from app.models.order import Order
    from app.models.user import User


class TransporterProfile(TimestampMixin, Base):
    """Admin-onboarded transporter profile and availability status."""

    __tablename__ = "transporter_profiles"
    __table_args__ = (
        CheckConstraint(
            "vehicle_type IN ('mini_truck', 'pickup_van', 'tractor_trolley', 'heavy_truck', 'tempo', 'other')",
            name="ck_transporter_profiles_vehicle_type",
        ),
        CheckConstraint(
            "availability_status IN ('available', 'busy', 'offline')",
            name="ck_transporter_profiles_availability",
        ),
        CheckConstraint(
            "account_status IN ('pending_verification', 'active', 'inactive', 'suspended')",
            name="ck_transporter_profiles_account_status",
        ),
        Index("ix_transporter_account_avail", "account_status", "availability_status"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone_number: Mapped[str] = mapped_column(String(15), nullable=False)
    transport_business_name: Mapped[str] = mapped_column(String(150), nullable=False)
    vehicle_type: Mapped[str] = mapped_column(String(40), nullable=False)
    vehicle_registration_ref: Mapped[str] = mapped_column(String(40), nullable=False)
    service_regions: Mapped[list[str]] = mapped_column(JSONBType, nullable=False, default=list)
    availability_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="available"
    )
    account_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="pending_verification"
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="transporter_profile")


class BuyerAddress(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Saved buyer delivery destinations."""

    __tablename__ = "buyer_addresses"
    __table_args__ = (
        Index("ix_buyer_addresses_buyer_default", "buyer_id", "is_default"),
    )

    buyer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    label: Mapped[str] = mapped_column(String(60), nullable=False)
    recipient_name: Mapped[str] = mapped_column(String(120), nullable=False)
    recipient_phone: Mapped[str] = mapped_column(String(15), nullable=False)
    address_line: Mapped[str] = mapped_column(String(250), nullable=False)
    locality: Mapped[str | None] = mapped_column(String(120), nullable=True)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    district: Mapped[str] = mapped_column(String(80), nullable=False)
    state: Mapped[str] = mapped_column(String(80), nullable=False)
    postal_code: Mapped[str] = mapped_column(String(6), nullable=False)
    delivery_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    buyer: Mapped["User"] = relationship(foreign_keys=[buyer_id])


class Delivery(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Order-linked pickup or transporter-assisted delivery workflow."""

    __tablename__ = "deliveries"
    __table_args__ = (
        CheckConstraint(
            "delivery_method IN ('buyer_pickup', 'transporter_delivery')",
            name="ck_deliveries_method",
        ),
        CheckConstraint(
            "status IN ("
            "'requested', 'awaiting_transporter', 'assigned', 'pickup_scheduled', "
            "'ready_for_pickup', 'picked_up', 'in_transit', 'delivery_attempted', "
            "'delivered', 'completed', 'cancelled', 'failed'"
            ")",
            name="ck_deliveries_status",
        ),
        Index(
            "uq_deliveries_single_active_per_order",
            "order_id",
            unique=True,
            postgresql_where=text("is_active_attempt = true"),
            sqlite_where=text("is_active_attempt = 1"),
        ),
        Index("ix_deliveries_order_created", "order_id", "created_at"),
        Index("ix_deliveries_buyer_status", "buyer_id", "status"),
        Index("ix_deliveries_farmer_status", "farmer_id", "status"),
        Index("ix_deliveries_transporter_status", "transporter_id", "status"),
    )

    delivery_reference: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="RESTRICT"),
        nullable=False,
    )
    buyer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    farmer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    transporter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    delivery_method: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="requested")
    is_active_attempt: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    pickup_address_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONBType, nullable=False)
    delivery_address_snapshot: Mapped[dict[str, Any] | None] = mapped_column(
        JSONBType, nullable=True
    )
    delivery_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    scheduled_pickup_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    scheduled_delivery_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    transporter_acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    farmer_ready_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    pickup_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    dispatched_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    failed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    order: Mapped["Order"] = relationship(back_populates="deliveries")
    buyer: Mapped["User"] = relationship(foreign_keys=[buyer_id])
    farmer: Mapped["User | None"] = relationship(foreign_keys=[farmer_id])
    transporter: Mapped["User | None"] = relationship(foreign_keys=[transporter_id])
    history: Mapped[list["DeliveryHistory"]] = relationship(
        back_populates="delivery", cascade="all, delete-orphan"
    )
    proofs: Mapped[list["DeliveryProof"]] = relationship(
        back_populates="delivery", cascade="all, delete-orphan"
    )


class DeliveryHistory(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only audit trail for every delivery transition, assignment, and schedule edit."""

    __tablename__ = "delivery_history"
    __table_args__ = (
        CheckConstraint(
            "actor_role IN ('buyer', 'farmer', 'transporter', 'admin')",
            name="ck_delivery_history_actor_role",
        ),
        Index("ix_delivery_history_delivery_created", "delivery_id", "created_at"),
    )

    delivery_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("deliveries.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    actor_role: Mapped[str] = mapped_column(String(20), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    new_status: Mapped[str] = mapped_column(String(30), nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    delivery: Mapped["Delivery"] = relationship(back_populates="history")
    actor: Mapped["User"] = relationship(foreign_keys=[actor_id])


class DeliveryProof(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Structured handover and delivery confirmation proof records."""

    __tablename__ = "delivery_proofs"
    __table_args__ = (
        CheckConstraint(
            "actor_role IN ('buyer', 'farmer', 'transporter')",
            name="ck_delivery_proofs_actor_role",
        ),
        CheckConstraint(
            "proof_type IN ('pickup_handover', 'farmer_handover', 'transporter_pickup', 'delivery_proof', 'buyer_receipt')",
            name="ck_delivery_proofs_type",
        ),
        CheckConstraint(
            "verification_status IN ('recorded', 'verified')",
            name="ck_delivery_proofs_verification",
        ),
        UniqueConstraint(
            "delivery_id",
            "proof_type",
            "actor_role",
            name="uq_delivery_proof_actor_stage",
        ),
        Index("ix_delivery_proofs_delivery_created", "delivery_id", "created_at"),
    )

    delivery_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("deliveries.id", ondelete="CASCADE"),
        nullable=False,
    )
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    actor_role: Mapped[str] = mapped_column(String(20), nullable=False)
    proof_type: Mapped[str] = mapped_column(String(40), nullable=False)
    reference_code: Mapped[str] = mapped_column(String(120), nullable=False)
    storage_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="recorded"
    )

    delivery: Mapped["Delivery"] = relationship(back_populates="proofs")
    uploaded_by: Mapped["User"] = relationship(foreign_keys=[uploaded_by_id])
