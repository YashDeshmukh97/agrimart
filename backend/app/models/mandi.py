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
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.pool import GroupPool
    from app.models.user import User


class Mandi(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "mandis"

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    market_code: Mapped[str | None] = mapped_column(String(40), unique=True, nullable=True)
    state: Mapped[str] = mapped_column(String(80), nullable=False)
    district: Mapped[str] = mapped_column(String(80), nullable=False)
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    operating_days: Mapped[str] = mapped_column(String(80), nullable=False, default="Mon-Sat")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    prices: Mapped[list["MandiPrice"]] = relationship(
        back_populates="mandi", cascade="all, delete-orphan"
    )
    group_pools: Mapped[list["GroupPool"]] = relationship(back_populates="mandi")
    price_alerts: Mapped[list["PriceAlert"]] = relationship(back_populates="mandi")


class MandiPrice(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "mandi_prices"
    __table_args__ = (
        CheckConstraint("min_price >= 0", name="ck_mandi_prices_min_non_negative"),
        CheckConstraint("modal_price >= min_price", name="ck_mandi_prices_modal_ge_min"),
        CheckConstraint("max_price >= modal_price", name="ck_mandi_prices_max_ge_modal"),
        UniqueConstraint(
            "mandi_id", "crop_name", "variety", "recorded_date",
            name="uq_mandi_crop_variety_date",
        ),
        Index("ix_mandi_prices_crop_date", "crop_name", "recorded_date"),
        Index("ix_mandi_prices_mandi_date", "mandi_id", "recorded_date"),
    )

    mandi_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mandis.id", ondelete="CASCADE"),
        nullable=False,
    )
    crop_name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    variety: Mapped[str] = mapped_column(String(100), nullable=False, default="Standard")
    min_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    modal_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    max_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False, default="quintal")
    arrival_quantity_tonnes: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    recorded_date: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[str] = mapped_column(String(80), nullable=False, default="admin_entry")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    mandi: Mapped["Mandi"] = relationship(back_populates="prices")


class PriceAlert(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "price_alerts"
    __table_args__ = (
        CheckConstraint("target_price > 0", name="ck_price_alerts_target_positive"),
        CheckConstraint("condition IN ('above', 'below')", name="ck_price_alerts_condition"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    mandi_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mandis.id", ondelete="CASCADE"),
        nullable=True,
    )
    crop_name: Mapped[str] = mapped_column(String(100), nullable=False)
    target_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    condition: Mapped[str] = mapped_column(String(10), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_triggered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    user: Mapped["User"] = relationship(back_populates="price_alerts")
    mandi: Mapped["Mandi | None"] = relationship(back_populates="price_alerts")
