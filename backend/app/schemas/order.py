from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.bid import PublicBuyerSummary
from app.schemas.crop import CropQualityGrade, CropUnit
from app.schemas.marketplace import PublicFarmerSummary
from app.schemas.pool import GroupOrderAllocationResponse

OrderStatus = Literal[
    "placed",
    "confirmed",
    "processing",
    "ready_for_pickup",
    "dispatched",
    "delivered",
    "completed",
    "cancelled",
    "pending_confirmation",
    "packed",
    "in_transit",
    "disputed",
]

FarmerNextOrderStatus = Literal[
    "confirmed",
    "processing",
    "ready_for_pickup",
    "dispatched",
    "delivered",
]

OrderActorRole = Literal["buyer", "farmer", "admin"]
OrderPaymentStatus = Literal[
    "pending",
    "paid",
    "failed",
    "refund_pending",
    "partially_refunded",
    "refunded",
    "reconciliation_required",
    "pending_not_integrated",
]


class ConvertBidToOrderRequest(BaseModel):
    """Optional delivery overrides when converting an accepted bid; commercial terms are server-derived."""

    model_config = ConfigDict(extra="forbid")

    delivery_address: str | None = Field(default=None, max_length=500)
    delivery_district: str | None = Field(default=None, max_length=80)
    delivery_state: str | None = Field(default=None, max_length=80)
    logistics_notes: str | None = Field(default=None, max_length=1000)


class OrderStatusUpdateRequest(BaseModel):
    status: FarmerNextOrderStatus
    note: str | None = Field(default=None, max_length=500)


class OrderDecisionNoteRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class OrderCancelRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class OrderHistoryResponse(BaseModel):
    id: UUID
    order_id: UUID
    actor_role: OrderActorRole
    actor_name: str
    is_self: bool
    previous_status: str | None = None
    new_status: str
    action: str
    note: str | None = None
    created_at: datetime


class OrderSummaryResponse(BaseModel):
    id: UUID
    order_number: str
    bid_id: UUID | None = None
    listing_id: UUID | None = None
    crop_name: str
    crop_category: str | None = None
    crop_variety: str | None = None
    crop_quality_grade: CropQualityGrade | None = None
    crop_image_urls: list[str] = Field(default_factory=list)
    quantity: Decimal
    unit: CropUnit
    agreed_price_per_unit: Decimal
    total_amount: Decimal
    status: OrderStatus
    payment_status: OrderPaymentStatus
    delivery_address: str
    delivery_district: str
    delivery_state: str
    logistics_notes: str | None = None
    inventory_deducted: bool
    inventory_restored: bool
    cancellation_reason: str | None = None
    cancelled_at: datetime | None = None
    confirmed_at: datetime | None = None
    completed_at: datetime | None = None
    can_cancel: bool
    is_demo: bool
    created_at: datetime
    updated_at: datetime
    farmer: PublicFarmerSummary | None = None
    buyer: PublicBuyerSummary
    pool_id: UUID | None = None
    pool_title: str | None = None
    is_group_order: bool = False
    origin_districts: list[str] = Field(default_factory=list)
    multi_origin_notice: str | None = None
    my_allocation: GroupOrderAllocationResponse | None = None


class OrderDetailResponse(OrderSummaryResponse):
    history: list[OrderHistoryResponse]
