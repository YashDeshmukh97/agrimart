import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONBType, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.auth import RefreshToken
    from app.models.bid import Bid
    from app.models.chat import ChatSession
    from app.models.crop import CropListing
    from app.models.logistics import TransporterProfile
    from app.models.mandi import PriceAlert
    from app.models.pool import GroupPool, GroupPoolMember
    from app.models.system import AdminAuditLog, Notification


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('farmer', 'buyer', 'transporter', 'admin')", name="ck_users_role"),
        CheckConstraint(
            "preferred_language IN ('en', 'hi', 'mr')", name="ck_users_preferred_language"
        ),
        CheckConstraint(
            "verification_status IN ('pending', 'verified', 'rejected')",
            name="ck_users_verification_status",
        ),
        Index("ix_users_role_active", "role", "is_active"),
        Index("ix_users_state_district", "state", "district"),
    )

    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(15), unique=True, nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(5), nullable=False, default="en")
    state: Mapped[str] = mapped_column(String(80), nullable=False)
    district: Mapped[str] = mapped_column(String(80), nullable=False)
    village_or_city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    profile_image_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    farmer_profile: Mapped["FarmerProfile | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    buyer_profile: Mapped["BuyerProfile | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    transporter_profile: Mapped["TransporterProfile | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    crop_listings: Mapped[list["CropListing"]] = relationship(
        back_populates="farmer",
        foreign_keys="CropListing.farmer_id",
    )
    created_pools: Mapped[list["GroupPool"]] = relationship(
        back_populates="creator",
        foreign_keys="GroupPool.creator_id",
    )
    pool_memberships: Mapped[list["GroupPoolMember"]] = relationship(back_populates="farmer")
    bids: Mapped[list["Bid"]] = relationship(back_populates="buyer")
    price_alerts: Mapped[list["PriceAlert"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    chat_sessions: Mapped[list["ChatSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    notifications: Mapped[list["Notification"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    admin_audit_logs: Mapped[list["AdminAuditLog"]] = relationship(back_populates="admin")
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class FarmerProfile(TimestampMixin, Base):
    __tablename__ = "farmer_profiles"
    __table_args__ = (
        CheckConstraint(
            "farm_size_acres IS NULL OR farm_size_acres >= 0",
            name="ck_farmer_profiles_farm_size_non_negative",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    farm_size_acres: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    primary_crops: Mapped[list[str]] = mapped_column(JSONBType, nullable=False, default=list)
    fpo_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    upi_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    bank_account_last4: Mapped[str | None] = mapped_column(String(4), nullable=True)
    kyc_doc_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)

    user: Mapped["User"] = relationship(back_populates="farmer_profile")


class BuyerProfile(TimestampMixin, Base):
    __tablename__ = "buyer_profiles"
    __table_args__ = (
        CheckConstraint(
            "business_type IN ('wholesaler', 'retailer', 'processor', 'exporter', 'mandi_trader', 'fpo_buyer')",
            name="ck_buyer_profiles_business_type",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    business_name: Mapped[str] = mapped_column(String(150), nullable=False)
    business_type: Mapped[str] = mapped_column(String(40), nullable=False)
    gst_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
    mandi_license_no: Mapped[str | None] = mapped_column(String(60), nullable=True)
    preferred_categories: Mapped[list[str]] = mapped_column(
        JSONBType, nullable=False, default=list
    )

    user: Mapped["User"] = relationship(back_populates="buyer_profile")
