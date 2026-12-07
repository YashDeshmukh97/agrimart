from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.crop import CropQualityGrade, CropStatus, CropUnit
from app.schemas.marketplace import PublicFarmerSummary

BidStatus = Literal[
    "pending", "countered", "accepted", "rejected", "withdrawn", "expired"
]
NegotiationAction = Literal["offer", "counter", "accept", "reject", "withdraw"]
BidActorRole = Literal["buyer", "farmer"]


class PlaceBidRequest(BaseModel):
    listing_id: UUID
    offered_price_per_unit: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    quantity_requested: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    message: str | None = Field(default=None, max_length=1000)


class CounterofferRequest(BaseModel):
    proposed_price_per_unit: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    proposed_quantity: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=3)
    message: str | None = Field(default=None, max_length=1000)


class BidDecisionRequest(BaseModel):
    message: str | None = Field(default=None, max_length=1000)


class PublicBuyerSummary(BaseModel):
    """Public non-PII buyer identity safe for farmer bid inspection."""

    display_name: str
    business_name: str | None = None
    business_type: str | None = None
    district: str
    state: str
    verification_status: Literal["pending", "verified", "rejected"]


class BidCropSummary(BaseModel):
    id: UUID
    crop_name: str
    category: str
    variety: str | None = None
    unit: CropUnit
    asking_price_per_unit: Decimal
    available_quantity: Decimal
    quality_grade: CropQualityGrade
    status: CropStatus
    district: str
    state: str
    image_urls: list[str] = Field(default_factory=list)
    is_demo: bool


class BidNegotiationResponse(BaseModel):
    id: UUID
    bid_id: UUID
    actor_role: BidActorRole
    actor_name: str
    is_self: bool
    action: NegotiationAction
    proposed_price_per_unit: Decimal
    proposed_quantity: Decimal
    note: str | None = None
    created_at: datetime


class BidSummaryResponse(BaseModel):
    id: UUID
    status: BidStatus
    last_actor_role: BidActorRole
    offered_price_per_unit: Decimal
    quantity_requested: Decimal
    total_amount: Decimal
    message: str | None = None
    awaiting_order_processing: bool
    order_id: UUID | None = None
    order_number: str | None = None
    expires_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    crop: BidCropSummary
    farmer: PublicFarmerSummary
    buyer: PublicBuyerSummary
    latest_negotiation_id: UUID | None = None


class BidDetailResponse(BidSummaryResponse):
    negotiation_history: list[BidNegotiationResponse]
