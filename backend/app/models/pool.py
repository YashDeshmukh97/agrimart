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
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now

if TYPE_CHECKING:
    from app.models.bid import Bid
    from app.models.crop import CropListing
    from app.models.mandi import Mandi
    from app.models.order import Order
    from app.models.user import User


class GroupPool(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "group_pools"
    __table_args__ = (
        CheckConstraint(
            "quality_grade IN ('A', 'B', 'C', 'organic')",
            name="ck_group_pools_quality_grade",
        ),
        CheckConstraint("target_quantity > 0", name="ck_group_pools_target_quantity_positive"),
        CheckConstraint(
            "current_quantity >= 0", name="ck_group_pools_current_quantity_non_negative"
        ),
        CheckConstraint(
            "allocated_quantity >= 0", name="ck_group_pools_allocated_quantity_non_negative"
        ),
        CheckConstraint(
            "allocated_quantity <= current_quantity",
            name="ck_group_pools_allocated_lte_current",
        ),
        CheckConstraint("unit IN ('kg', 'quintal', 'ton')", name="ck_group_pools_unit"),
        CheckConstraint(
            "target_price_per_unit > 0", name="ck_group_pools_target_price_positive"
        ),
        CheckConstraint(
            "status IN ('draft', 'open', 'target_reached', 'locked', 'bidding', 'bid_accepted', 'order_created', 'completed', 'sold', 'cancelled', 'expired')",
            name="ck_group_pools_status",
        ),
        CheckConstraint(
            "moderation_status IN ('clear', 'flagged', 'under_review', 'archived_by_admin')",
            name="ck_group_pools_moderation_status",
        ),
        Index("ix_group_pools_filter", "status", "crop_name", "state", "district"),
        Index("ix_group_pools_deadline", "deadline_at"),
        Index("ix_group_pools_moderation_status", "moderation_status"),
    )

    creator_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mandi_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mandis.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    crop_name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    variety: Mapped[str | None] = mapped_column(String(100), nullable=True)
    quality_grade: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    current_quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("0.000")
    )
    allocated_quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("0.000")
    )
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    target_price_per_unit: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    state: Mapped[str] = mapped_column(String(80), nullable=False)
    district: Mapped[str] = mapped_column(String(80), nullable=False)
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    moderation_status: Mapped[str] = mapped_column(String(30), nullable=False, default="clear")
    moderation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    moderated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    moderated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    creator: Mapped["User"] = relationship(
        back_populates="created_pools", foreign_keys=[creator_id]
    )
    moderated_by: Mapped["User | None"] = relationship(foreign_keys=[moderated_by_id])
    mandi: Mapped["Mandi | None"] = relationship(back_populates="group_pools")
    members: Mapped[list["GroupPoolMember"]] = relationship(
        back_populates="pool", cascade="all, delete-orphan"
    )
    bids: Mapped[list["Bid"]] = relationship(
        back_populates="pool", cascade="all, delete-orphan"
    )
    orders: Mapped[list["Order"]] = relationship(back_populates="pool")
    allocations: Mapped[list["GroupOrderAllocation"]] = relationship(back_populates="pool")


class GroupPoolMember(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "group_pool_members"
    __table_args__ = (
        CheckConstraint(
            "contributed_quantity > 0",
            name="ck_group_pool_members_quantity_positive",
        ),
        CheckConstraint(
            "allocated_quantity >= 0",
            name="ck_group_pool_members_allocated_non_negative",
        ),
        CheckConstraint(
            "allocated_quantity <= contributed_quantity",
            name="ck_group_pool_members_allocated_lte_contributed",
        ),
        CheckConstraint(
            "status IN ('joined', 'confirmed', 'withdrawn')",
            name="ck_group_pool_members_status",
        ),
        Index(
            "uq_pool_farmer_active",
            "pool_id",
            "farmer_id",
            unique=True,
            postgresql_where=text("status IN ('joined', 'confirmed')"),
            sqlite_where=text("status IN ('joined', 'confirmed')"),
        ),
        Index("ix_group_pool_members_listing", "crop_listing_id", "status"),
    )

    pool_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("group_pools.id", ondelete="CASCADE"),
        nullable=False,
    )
    farmer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    crop_listing_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("crop_listings.id", ondelete="SET NULL"),
        nullable=True,
    )
    contributed_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    allocated_quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("0.000")
    )
    share_percentage: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="joined")
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    withdrawal_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )

    pool: Mapped["GroupPool"] = relationship(back_populates="members")
    farmer: Mapped["User"] = relationship(back_populates="pool_memberships")
    crop_listing: Mapped["CropListing | None"] = relationship(back_populates="pool_memberships")
    allocations: Mapped[list["GroupOrderAllocation"]] = relationship(back_populates="member")


class GroupOrderAllocation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Persistent deterministic pro-rata allocation & manual settlement tracking for group pool orders."""

    __tablename__ = "group_order_allocations"
    __table_args__ = (
        CheckConstraint("contributed_quantity_snapshot > 0", name="ck_goa_contributed_positive"),
        CheckConstraint("allocated_quantity > 0", name="ck_goa_allocated_positive"),
        CheckConstraint(
            "allocated_quantity <= contributed_quantity_snapshot",
            name="ck_goa_allocated_lte_contributed",
        ),
        CheckConstraint("agreed_price_per_unit > 0", name="ck_goa_price_positive"),
        CheckConstraint("allocated_amount > 0", name="ck_goa_amount_positive"),
        CheckConstraint(
            "payout_status IN ('pending_settlement', 'ready_for_manual_payout', 'settled_manually', 'cancelled')",
            name="ck_goa_payout_status",
        ),
        UniqueConstraint("order_id", "member_id", name="uq_group_alloc_order_member"),
        Index("ix_group_order_alloc_order", "order_id"),
        Index("ix_group_order_alloc_farmer_payout", "farmer_id", "payout_status"),
        Index("ix_group_order_alloc_pool", "pool_id"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    pool_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("group_pools.id", ondelete="RESTRICT"),
        nullable=False,
    )
    member_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("group_pool_members.id", ondelete="RESTRICT"),
        nullable=False,
    )
    farmer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    crop_listing_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("crop_listings.id", ondelete="SET NULL"),
        nullable=True,
    )
    contributed_quantity_snapshot: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    allocated_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    allocation_share_percentage: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    agreed_price_per_unit: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    allocated_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payout_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="pending_settlement"
    )
    settlement_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pickup_state: Mapped[str] = mapped_column(String(80), nullable=False)
    pickup_district: Mapped[str] = mapped_column(String(80), nullable=False)
    pickup_location_note: Mapped[str | None] = mapped_column(String(200), nullable=True)

    order: Mapped["Order"] = relationship(back_populates="allocations")
    pool: Mapped["GroupPool"] = relationship(back_populates="allocations")
    member: Mapped["GroupPoolMember"] = relationship(back_populates="allocations")
    farmer: Mapped["User"] = relationship(foreign_keys=[farmer_id])
    crop_listing: Mapped["CropListing | None"] = relationship(foreign_keys=[crop_listing_id])
