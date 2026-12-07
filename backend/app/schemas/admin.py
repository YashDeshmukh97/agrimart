from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


UserStatusAction = Literal["activate", "deactivate", "suspend", "reactivate"]
FarmerEffectiveStatus = Literal["pending", "verified", "rejected", "suspended"]
CropModerationAction = Literal["flag", "under_review", "clear", "archive", "restore"]
CropModerationStatus = Literal["clear", "flagged", "under_review", "archived_by_admin"]
AdminReportType = Literal[
    "users",
    "farmers",
    "crops",
    "orders",
    "bids",
    "payments",
    "refunds",
    "deliveries",
    "transporters",
]


class AdminControlCenterInfoResponse(BaseModel):
    module: str
    status: str
    endpoints_prefix: str


class AdminDashboardKPIsResponse(BaseModel):
    total_users: int
    active_farmers: int
    active_buyers: int
    active_transporters: int
    pending_transporter_verification: int
    pending_farmer_verification: int
    total_crop_listings: int
    active_crop_listings: int
    pending_moderation_cases: int
    total_orders: int
    orders_awaiting_fulfilment: int
    completed_orders: int
    cancelled_orders: int
    total_bids: int
    accepted_bids: int
    total_deliveries: int
    deliveries_in_transit: int
    completed_deliveries: int
    failed_deliveries: int
    total_payments: int
    captured_payments: int
    pending_refunds: int
    reconciliation_required_payments: int
    total_order_value: Decimal
    completed_order_value: Decimal
    captured_payment_value: Decimal
    refunded_value: Decimal


class DateCountValuePoint(BaseModel):
    date: str
    count: int
    value: Decimal | None = None


class FarmerBuyerGrowthPoint(BaseModel):
    date: str
    farmers: int
    buyers: int
    transporters: int


class LabelCountPoint(BaseModel):
    label: str
    count: int
    value: Decimal | None = None


class OrderOutcomePoint(BaseModel):
    date: str
    completed: int
    cancelled: int
    active: int


class AdminFinancialSummary(BaseModel):
    transaction_count: int
    total_order_value: Decimal
    captured_payment_value: Decimal
    refunded_value: Decimal
    disclaimer: str


class AdminAnalyticsResponse(BaseModel):
    user_registration_trend: list[DateCountValuePoint]
    farmer_buyer_growth: list[FarmerBuyerGrowthPoint]
    crop_category_distribution: list[LabelCountPoint]
    crop_status_distribution: list[LabelCountPoint]
    orders_over_time: list[DateCountValuePoint]
    order_completion_vs_cancellation: list[OrderOutcomePoint]
    bid_acceptance_trend: list[DateCountValuePoint]
    delivery_status_distribution: list[LabelCountPoint]
    payment_status_distribution: list[LabelCountPoint]
    financial_summary: AdminFinancialSummary


class AdminUserSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    phone: str
    email: str | None
    role: Literal["farmer", "buyer", "transporter", "admin"]
    state: str
    district: str
    village_or_city: str | None
    verification_status: Literal["pending", "verified", "rejected"]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AdminUserActivitySummary(BaseModel):
    listings_count: int
    bids_count: int
    orders_as_buyer_count: int
    orders_as_farmer_count: int
    deliveries_count: int
    payments_count: int
    active_refresh_sessions: int


class AdminLinkedCropPreview(BaseModel):
    id: UUID
    crop_name: str
    category: str
    quantity: Decimal
    unit: str
    status: str
    moderation_status: str
    created_at: datetime


class AdminLinkedOrderPreview(BaseModel):
    id: UUID
    order_number: str
    crop_name: str
    total_amount: Decimal
    status: str
    payment_status: str
    created_at: datetime


class AdminAuditLogResponse(BaseModel):
    id: UUID
    admin_id: UUID
    admin_name: str
    action: str
    target_type: str
    target_id: UUID
    request_id: str | None
    outcome: Literal["success", "failure"]
    details: dict[str, Any]
    created_at: datetime


class AdminUserDetailResponse(BaseModel):
    user: AdminUserSummaryResponse
    farmer_profile: dict[str, Any] | None = None
    buyer_profile: dict[str, Any] | None = None
    transporter_profile: dict[str, Any] | None = None
    activity: AdminUserActivitySummary
    recent_listings: list[AdminLinkedCropPreview]
    recent_orders: list[AdminLinkedOrderPreview]
    recent_audit_logs: list[AdminAuditLogResponse]


class AdminUserStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: UserStatusAction
    reason: str = Field(..., min_length=3, max_length=500)


class AdminReasonOptionalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)


class AdminReasonRequiredRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(..., min_length=3, max_length=500)


class AdminFarmerSummaryResponse(BaseModel):
    user_id: UUID
    full_name: str
    phone: str
    email: str | None
    state: str
    district: str
    village_or_city: str | None
    farm_size_acres: Decimal | None
    fpo_name: str | None
    primary_crops: list[str]
    verification_status: Literal["pending", "verified", "rejected"]
    is_active: bool
    effective_status: FarmerEffectiveStatus
    crop_listing_count: int
    order_count: int
    created_at: datetime


class AdminBuyerSummaryResponse(BaseModel):
    user_id: UUID
    full_name: str
    phone: str
    email: str | None
    state: str
    district: str
    business_name: str | None
    business_type: str | None
    gst_number: str | None
    mandi_license_no: str | None
    preferred_categories: list[str]
    verification_status: Literal["pending", "verified", "rejected"]
    is_active: bool
    bids_count: int
    orders_placed_count: int
    completed_orders_count: int
    cancelled_orders_count: int
    created_at: datetime


class AdminBuyerBidPreview(BaseModel):
    id: UUID
    crop_name: str | None
    offered_price_per_unit: Decimal
    quantity_requested: Decimal
    total_amount: Decimal
    status: str
    created_at: datetime


class AdminBuyerDetailResponse(BaseModel):
    buyer: AdminBuyerSummaryResponse
    recent_bids: list[AdminBuyerBidPreview]
    recent_orders: list[AdminLinkedOrderPreview]


class AdminCropSummaryResponse(BaseModel):
    id: UUID
    farmer_id: UUID
    farmer_name: str
    farmer_district: str
    farmer_state: str
    crop_name: str
    category: str
    variety: str | None
    quantity: Decimal
    initial_quantity: Decimal
    unit: str
    min_price_per_unit: Decimal
    quality_grade: str
    status: str
    archive_reason: str | None
    archived_at: datetime | None
    moderation_status: CropModerationStatus
    moderation_note: str | None
    moderated_at: datetime | None
    moderated_by_id: UUID | None
    created_at: datetime


class AdminCropDetailResponse(BaseModel):
    crop: AdminCropSummaryResponse
    farmer_verification_status: str
    farmer_is_active: bool
    has_historical_relations: bool
    bids_count: int
    orders_count: int
    moderation_history: list[AdminAuditLogResponse]


class AdminCropModerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: CropModerationAction
    reason: str = Field(..., min_length=3, max_length=500)


class AdminOrderSummaryResponse(BaseModel):
    id: UUID
    order_number: str
    buyer_id: UUID
    buyer_name: str
    farmer_id: UUID | None
    farmer_name: str | None
    crop_name: str
    crop_category: str | None
    quantity: Decimal
    unit: str
    agreed_price_per_unit: Decimal
    total_amount: Decimal
    status: str
    payment_status: str
    delivery_method: str | None
    delivery_status: str | None
    delivery_reference: str | None
    created_at: datetime


class AdminOrderHistoryItem(BaseModel):
    id: UUID
    actor_role: str
    actor_name: str
    previous_status: str | None
    new_status: str
    action: str
    note: str | None
    created_at: datetime


class AdminOrderDetailResponse(BaseModel):
    order: AdminOrderSummaryResponse
    delivery_address: str
    delivery_district: str
    delivery_state: str
    logistics_notes: str | None
    inventory_deducted: bool
    inventory_restored: bool
    cancellation_reason: str | None
    confirmed_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None
    history: list[AdminOrderHistoryItem]


class AdminBidSummaryResponse(BaseModel):
    id: UUID
    target_type: Literal["listing", "pool"]
    listing_id: UUID | None
    pool_id: UUID | None
    crop_name: str
    buyer_id: UUID
    buyer_name: str
    farmer_id: UUID | None
    farmer_name: str | None
    offered_price_per_unit: Decimal
    quantity_requested: Decimal
    total_amount: Decimal
    status: str
    last_actor_role: str
    created_at: datetime


class AdminBidNegotiationItem(BaseModel):
    id: UUID
    sender_role: str
    sender_name: str
    action: str
    proposed_price_per_unit: Decimal
    proposed_quantity: Decimal
    note: str | None
    created_at: datetime


class AdminBidDetailResponse(BaseModel):
    bid: AdminBidSummaryResponse
    message: str | None
    expires_at: datetime | None
    order_id: UUID | None
    order_number: str | None
    negotiations: list[AdminBidNegotiationItem]


class AdminPaymentSummaryResponse(BaseModel):
    id: UUID
    payment_reference: str
    order_id: UUID
    order_number: str
    order_status: str
    buyer_id: UUID
    buyer_name: str
    provider: str
    amount: Decimal
    amount_paise: int
    currency: str
    status: str
    payment_method: str | None
    is_primary_capture: bool
    needs_reconciliation: bool
    reconciliation_reason: str | None
    refunded_amount: Decimal
    refund_status_summary: str
    gateway_signature_verified: bool
    captured_at: datetime | None
    created_at: datetime


class AdminRefundSummaryItem(BaseModel):
    id: UUID
    refund_reference: str
    amount: Decimal
    status: str
    reason: str | None
    failure_reason: str | None
    processed_at: datetime | None
    created_at: datetime


class AdminWebhookSummaryItem(BaseModel):
    id: UUID
    event_id: str
    event_type: str
    processing_status: str
    signature_verified: bool
    outcome_note: str | None
    processed_at: datetime | None
    created_at: datetime


class AdminPaymentDetailResponse(BaseModel):
    payment: AdminPaymentSummaryResponse
    gateway_order_id: str | None
    gateway_payment_id: str | None
    failure_code: str | None
    failure_reason: str | None
    verified_at: datetime | None
    refunds: list[AdminRefundSummaryItem]
    webhook_events: list[AdminWebhookSummaryItem]


class AdminRefundRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Decimal | None = Field(default=None, gt=0)
    reason: str = Field(..., min_length=3, max_length=500)


class AdminReportResponse(BaseModel):
    report_type: AdminReportType
    columns: list[str]
    rows: list[dict[str, Any]]
    total: int
    page: int
    page_size: int
    total_pages: int
    generated_at: datetime
