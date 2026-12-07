import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.crop import CropListing
    from app.models.order import Order
    from app.models.pool import GroupPool
    from app.models.user import User


class Bid(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "bids"
    __table_args__ = (
        CheckConstraint(
            "(listing_id IS NOT NULL AND pool_id IS NULL) OR (listing_id IS NULL AND pool_id IS NOT NULL)",
            name="ck_bid_target_xor",
        ),
        CheckConstraint("quantity_requested > 0", name="ck_bids_quantity_positive"),
        CheckConstraint("offered_price_per_unit > 0", name="ck_bids_price_positive"),
        CheckConstraint(
            "status IN ('pending', 'countered', 'accepted', 'rejected', 'withdrawn', 'expired')",
            name="ck_bids_status",
        ),
        Index("ix_bids_listing_status", "listing_id", "status"),
        Index("ix_bids_pool_status", "pool_id", "status"),
        Index("ix_bids_buyer_status", "buyer_id", "status"),
        Index("ix_bids_created_at", "created_at"),
    )

    listing_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("crop_listings.id", ondelete="CASCADE"),
        nullable=True,
    )
    pool_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("group_pools.id", ondelete="CASCADE"),
        nullable=True,
    )
    buyer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    quantity_requested: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    offered_price_per_unit: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    last_actor_role: Mapped[str] = mapped_column(String(20), nullable=False, default="buyer")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    listing: Mapped["CropListing | None"] = relationship(back_populates="bids")
    pool: Mapped["GroupPool | None"] = relationship(back_populates="bids")
    buyer: Mapped["User"] = relationship(back_populates="bids")
    negotiations: Mapped[list["BidNegotiation"]] = relationship(
        back_populates="bid", cascade="all, delete-orphan"
    )
    order: Mapped["Order | None"] = relationship(back_populates="bid", uselist=False)


class BidNegotiation(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "bid_negotiations"
    __table_args__ = (
        CheckConstraint(
            "action IN ('offer', 'counter', 'accept', 'reject', 'withdraw')",
            name="ck_bid_negotiations_action",
        ),
    )

    bid_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("bids.id", ondelete="CASCADE"),
        nullable=False,
    )
    sender_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    sender_role: Mapped[str] = mapped_column(String(20), nullable=False)
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    proposed_price_per_unit: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    proposed_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    bid: Mapped["Bid"] = relationship(back_populates="negotiations")
    sender: Mapped["User"] = relationship()
