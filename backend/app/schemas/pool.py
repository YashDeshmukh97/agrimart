from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.bid import PublicBuyerSummary
from app.schemas.crop import CropQualityGrade, CropUnit

PoolUnit = Literal["kg", "quintal", "ton"]

PoolStatus = Literal[
    "draft",
    "open",
    "target_reached",
    "locked",
    "bidding",
    "bid_accepted",
    "order_created",
    "completed",
    "sold",
    "cancelled",
    "expired",
]

PoolModerationStatus = Literal[
    "clear",
    "flagged",
    "under_review",
    "archived_by_admin",
]

PoolMemberStatus = Literal["joined", "confirmed", "withdrawn"]

AllocationPayoutStatus = Literal[
    "pending_settlement",
    "ready_for_manual_payout",
    "settled_manually",
    "cancelled",
]

PoolSortBy = Literal[
    "newest",
    "target_desc",
    "fill_desc",
    "deadline_asc",
    "price_asc",
]


def _normalize_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class PoolCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=160)
    description: str | None = Field(default=None, max_length=1500)
    crop_name: str = Field(min_length=2, max_length=100)
    category: str = Field(default="Other", min_length=2, max_length=60)
    variety: str | None = Field(default=None, max_length=100)
    quality_grade: CropQualityGrade = "A"
    target_quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    unit: PoolUnit = "quintal"
    target_price_per_unit: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    state: str = Field(min_length=2, max_length=80)
    district: str = Field(min_length=2, max_length=80)
    deadline_at: datetime
    initial_status: Literal["draft", "open"] = "open"
    initial_listing_id: UUID | None = None
    initial_contribution_quantity: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=3
    )

    @field_validator("title", "crop_name", "category", "state", "district")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("description", "variety")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("deadline_at")
    @classmethod
    def validate_deadline_at(cls, value: datetime) -> datetime:
        normalized = _normalize_utc(value)
        assert normalized is not None
        if normalized <= datetime.now(timezone.utc):
            raise ValueError("Pool deadline must be in the future.")
        return normalized


class PoolJoinRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    listing_id: UUID
    contributed_quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)


class PoolWithdrawRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)


class PoolActionNoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)


class PoolPlaceBidRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    offered_price_per_unit: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    quantity_requested: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=3
    )
    message: str | None = Field(default=None, max_length=500)
    expires_at: datetime | None = None

    @field_validator("expires_at")
    @classmethod
    def validate_bid_expiry(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        normalized = _normalize_utc(value)
        assert normalized is not None
        if normalized <= datetime.now(timezone.utc):
            raise ValueError("Bid expiration must be in the future.")
        return normalized


class PoolUpdateBidRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    offered_price_per_unit: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=2
    )
    quantity_requested: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=3
    )
    message: str | None = Field(default=None, max_length=500)


class PoolAcceptBidRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delivery_address: str | None = Field(default=None, max_length=300)
    delivery_district: str | None = Field(default=None, max_length=80)
    delivery_state: str | None = Field(default=None, max_length=80)
    logistics_notes: str | None = Field(default=None, max_length=500)


class PoolModerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    moderation_status: PoolModerationStatus
    moderation_reason: str | None = Field(default=None, max_length=500)


class AllocationSettleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    settlement_reference: str = Field(min_length=3, max_length=120)
    settlement_note: str | None = Field(default=None, max_length=500)

    @field_validator("settlement_reference")
    @classmethod
    def strip_reference(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Settlement reference must be at least 3 characters.")
        return cleaned


class PublicPoolMemberItem(BaseModel):
    id: UUID
    pool_id: UUID
    farmer_id: UUID | None = None
    listing_id: UUID | None = None
    farmer_display_name: str
    village_or_city: str | None = None
    district: str
    state: str
    verification_status: str
    contributed_quantity: Decimal
    allocated_quantity: Decimal
    share_percentage: Decimal
    status: PoolMemberStatus
    joined_at: datetime
    withdrawn_at: datetime | None = None
    withdrawal_reason: str | None = None
    is_self: bool = False


class PoolBidItemResponse(BaseModel):
    id: UUID
    pool_id: UUID
    status: str
    offered_price_per_unit: Decimal
    quantity_requested: Decimal
    total_amount: Decimal
    message: str | None = None
    buyer: PublicBuyerSummary
    is_own_bid: bool = False
    order_id: UUID | None = None
    order_number: str | None = None
    expires_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PoolLinkedOrderSummary(BaseModel):
    id: UUID
    order_number: str
    bid_id: UUID | None = None
    quantity: Decimal
    unit: CropUnit
    agreed_price_per_unit: Decimal
    total_amount: Decimal
    status: str
    payment_status: str
    delivery_district: str
    delivery_state: str
    origin_districts: list[str] = Field(default_factory=list)
    created_at: datetime


class GroupOrderAllocationResponse(BaseModel):
    id: UUID
    order_id: UUID
    order_number: str | None = None
    order_status: str | None = None
    pool_id: UUID
    pool_title: str | None = None
    member_id: UUID
    farmer_id: UUID
    farmer_name: str
    farmer_district: str
    farmer_state: str
    crop_listing_id: UUID | None = None
    crop_name: str
    unit: CropUnit
    contributed_quantity_snapshot: Decimal
    allocated_quantity: Decimal
    allocation_share_percentage: Decimal
    agreed_price_per_unit: Decimal
    allocated_amount: Decimal
    buyer_payment_status: str | None = None
    payout_status: AllocationPayoutStatus
    settlement_reference: str | None = None
    settled_at: datetime | None = None
    pickup_state: str
    pickup_district: str
    pickup_location_note: str | None = None
    created_at: datetime
    updated_at: datetime


class GroupPoolSummaryResponse(BaseModel):
    id: UUID
    creator_id: UUID
    creator_name: str
    title: str
    description: str | None = None
    crop_name: str
    category: str | None = None
    variety: str | None = None
    quality_grade: CropQualityGrade
    target_quantity: Decimal
    current_quantity: Decimal
    allocated_quantity: Decimal
    remaining_capacity: Decimal
    available_for_order: Decimal
    fill_percentage: Decimal
    unit: CropUnit
    target_price_per_unit: Decimal
    state: str
    district: str
    status: PoolStatus
    moderation_status: PoolModerationStatus
    moderation_reason: str | None = None
    deadline_at: datetime
    member_count: int
    active_bids_count: int
    order_count: int
    viewer_is_creator: bool = False
    viewer_is_member: bool = False
    viewer_contributed_quantity: Decimal = Decimal("0.000")
    is_demo: bool = False
    created_at: datetime
    updated_at: datetime


class GroupPoolDetailResponse(GroupPoolSummaryResponse):
    members: list[PublicPoolMemberItem] = Field(default_factory=list)
    bids: list[PoolBidItemResponse] = Field(default_factory=list)
    orders: list[PoolLinkedOrderSummary] = Field(default_factory=list)
    allocations: list[GroupOrderAllocationResponse] = Field(default_factory=list)
    multi_origin_districts: list[str] = Field(default_factory=list)
    manual_settlement_notice: str = (
        "Buyer payments are recorded per collective order in test mode. "
        "Individual farmer payout disbursements require manual administrator settlement verification."
    )
