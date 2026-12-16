import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.bid import Bid
    from app.models.crop import CropListing
    from app.models.logistics import Delivery
    from app.models.payment import Payment, PaymentRefund
    from app.models.pool import GroupOrderAllocation, GroupPool
    from app.models.user import User


class Order(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_orders_quantity_positive"),
        CheckConstraint(
            "agreed_price_per_unit > 0", name="ck_orders_agreed_price_positive"
        ),
        CheckConstraint(
            "status IN ("
            "'placed', 'confirmed', 'processing', 'ready_for_pickup', "
            "'dispatched', 'delivered', 'completed', 'cancelled', "
            "'pending_confirmation', 'packed', 'in_transit', 'disputed'"
            ")",
            name="ck_orders_status",
        ),
        CheckConstraint(
            "payment_status IN ("
            "'pending', 'paid', 'failed', 'refund_pending', "
            "'partially_refunded', 'refunded', 'reconciliation_required', "
            "'pending_not_integrated'"
            ")",
            name="ck_orders_payment_status",
        ),
        Index("ix_orders_buyer_status", "buyer_id", "status"),
        Index("ix_orders_farmer_status", "farmer_id", "status"),
        Index("ix_orders_created_at", "created_at"),
    )

    order_number: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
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
    listing_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("crop_listings.id", ondelete="SET NULL"),
        nullable=True,
    )
    pool_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("group_pools.id", ondelete="SET NULL"),
        nullable=True,
    )
    bid_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("bids.id", ondelete="SET NULL"),
        unique=True,
        nullable=True,
    )
    crop_name: Mapped[str] = mapped_column(String(100), nullable=False)
    crop_category: Mapped[str | None] = mapped_column(String(60), nullable=True)
    crop_variety: Mapped[str | None] = mapped_column(String(100), nullable=True)
    crop_quality_grade: Mapped[str | None] = mapped_column(String(20), nullable=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    agreed_price_per_unit: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    delivery_address: Mapped[str] = mapped_column(Text, nullable=False)
    delivery_district: Mapped[str] = mapped_column(String(80), nullable=False)
    delivery_state: Mapped[str] = mapped_column(String(80), nullable=False)
    logistics_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="placed"
    )
    payment_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="pending"
    )
    inventory_deducted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    inventory_restored: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancelled_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dispute_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    buyer: Mapped["User"] = relationship(foreign_keys=[buyer_id])
    farmer: Mapped["User | None"] = relationship(foreign_keys=[farmer_id])
    cancelled_by: Mapped["User | None"] = relationship(foreign_keys=[cancelled_by_id])
    listing: Mapped["CropListing | None"] = relationship(back_populates="orders")
    pool: Mapped["GroupPool | None"] = relationship(back_populates="orders")
    bid: Mapped["Bid | None"] = relationship(back_populates="order")
    history: Mapped[list["OrderHistory"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )
    payments: Mapped[list["Payment"]] = relationship(back_populates="order")
    refunds: Mapped[list["PaymentRefund"]] = relationship(back_populates="order")
    deliveries: Mapped[list["Delivery"]] = relationship(back_populates="order")
    allocations: Mapped[list["GroupOrderAllocation"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )


class OrderHistory(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only audit trail of order creation, fulfilment updates, and cancellations."""

    __tablename__ = "order_history"
    __table_args__ = (
        CheckConstraint(
            "actor_role IN ('buyer', 'farmer', 'admin')",
            name="ck_order_history_actor_role",
        ),
        Index("ix_order_history_order_created", "order_id", "created_at"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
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
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    order: Mapped["Order"] = relationship(back_populates="history")
    actor: Mapped["User"] = relationship(foreign_keys=[actor_id])
