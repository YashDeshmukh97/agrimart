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
    UniqueConstraint,
    Uuid,
    func,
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
        CheckConstraint("unit IN ('kg', 'quintal', 'ton')", name="ck_group_pools_unit"),
        CheckConstraint(
            "target_price_per_unit > 0", name="ck_group_pools_target_price_positive"
        ),
        CheckConstraint(
            "status IN ('open', 'locked', 'bidding', 'sold', 'cancelled')",
            name="ck_group_pools_status",
        ),
        Index("ix_group_pools_filter", "status", "crop_name", "state", "district"),
        Index("ix_group_pools_deadline", "deadline_at"),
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
    target_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    current_quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("0.000")
    )
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    target_price_per_unit: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    state: Mapped[str] = mapped_column(String(80), nullable=False)
    district: Mapped[str] = mapped_column(String(80), nullable=False)
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    creator: Mapped["User"] = relationship(back_populates="created_pools")
    mandi: Mapped["Mandi | None"] = relationship(back_populates="group_pools")
    members: Mapped[list["GroupPoolMember"]] = relationship(
        back_populates="pool", cascade="all, delete-orphan"
    )
    bids: Mapped[list["Bid"]] = relationship(
        back_populates="pool", cascade="all, delete-orphan"
    )
    orders: Mapped[list["Order"]] = relationship(back_populates="pool")


class GroupPoolMember(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "group_pool_members"
    __table_args__ = (
        CheckConstraint(
            "contributed_quantity > 0",
            name="ck_group_pool_members_quantity_positive",
        ),
        CheckConstraint(
            "status IN ('joined', 'confirmed', 'withdrawn')",
            name="ck_group_pool_members_status",
        ),
        UniqueConstraint("pool_id", "farmer_id", name="uq_pool_farmer"),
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

    pool: Mapped["GroupPool"] = relationship(back_populates="members")
    farmer: Mapped["User"] = relationship(back_populates="pool_memberships")
    crop_listing: Mapped["CropListing | None"] = relationship(back_populates="pool_memberships")
