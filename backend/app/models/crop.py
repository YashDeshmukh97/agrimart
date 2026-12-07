import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONBType, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.bid import Bid
    from app.models.order import Order
    from app.models.pool import GroupPoolMember
    from app.models.user import User


class CropListing(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "crop_listings"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_crop_listings_quantity_non_negative"),
        CheckConstraint("initial_quantity > 0", name="ck_crop_listings_initial_quantity_positive"),
        CheckConstraint("unit IN ('kg', 'quintal', 'ton')", name="ck_crop_listings_unit"),
        CheckConstraint("min_price_per_unit > 0", name="ck_crop_listings_min_price_positive"),
        CheckConstraint(
            "quality_grade IN ('A', 'B', 'C', 'organic')",
            name="ck_crop_listings_quality_grade",
        ),
        CheckConstraint(
            "status IN ('draft', 'active', 'in_pool', 'reserved', 'sold', 'expired', 'archived')",
            name="ck_crop_listings_status",
        ),
        CheckConstraint(
            "archive_reason IS NULL OR archive_reason IN ('manual', 'historical_records', 'admin_moderation')",
            name="ck_crop_listings_archive_reason",
        ),
        CheckConstraint(
            "moderation_status IN ('clear', 'flagged', 'under_review', 'archived_by_admin')",
            name="ck_crop_listings_moderation_status",
        ),
        Index("ix_crop_listings_market_filter", "status", "category", "state", "district"),
        Index("ix_crop_listings_crop_name", "crop_name"),
        Index("ix_crop_listings_farmer_status", "farmer_id", "status"),
        Index("ix_crop_listings_moderation_status", "moderation_status"),
        Index("ix_crop_listings_created_at", "created_at"),
    )

    farmer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    crop_name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    variety: Mapped[str | None] = mapped_column(String(100), nullable=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    initial_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    min_price_per_unit: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    quality_grade: Mapped[str] = mapped_column(String(20), nullable=False)
    harvest_date: Mapped[date] = mapped_column(Date, nullable=False)
    available_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[str] = mapped_column(String(80), nullable=False)
    district: Mapped[str] = mapped_column(String(80), nullable=False)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    image_urls: Mapped[list[str]] = mapped_column(JSONBType, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    archive_reason: Mapped[str | None] = mapped_column(String(40), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    moderation_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    moderation_status: Mapped[str] = mapped_column(String(30), nullable=False, default="clear")
    moderated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    moderated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    farmer: Mapped["User"] = relationship(
        back_populates="crop_listings",
        foreign_keys=[farmer_id],
    )
    moderated_by: Mapped["User | None"] = relationship(foreign_keys=[moderated_by_id])
    pool_memberships: Mapped[list["GroupPoolMember"]] = relationship(
        back_populates="crop_listing"
    )
    bids: Mapped[list["Bid"]] = relationship(
        back_populates="listing", cascade="all, delete-orphan"
    )
    orders: Mapped[list["Order"]] = relationship(back_populates="listing")
