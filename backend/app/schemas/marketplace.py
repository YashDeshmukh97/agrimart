from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.crop import CropQualityGrade, CropStatus, CropUnit
from app.schemas.mandi import FreshnessStatus

MarketplaceSortBy = Literal[
    "newest",
    "oldest",
    "price_asc",
    "price_desc",
    "quantity_desc",
    "quantity_asc",
]


class PublicFarmerSummary(BaseModel):
    """Public non-PII farmer attributes safe for marketplace discovery."""

    display_name: str
    farm_name: str | None = None
    village_or_city: str | None = None
    district: str
    state: str
    verification_status: Literal["pending", "verified", "rejected"]
    farm_size_acres: Decimal | None = None
    primary_crops: list[str] = Field(default_factory=list)


class MandiBenchmarkSummary(BaseModel):
    """Optional nearest mandi benchmark derived from real or demo mandi_prices rows."""

    mandi_name: str
    district: str
    state: str
    min_price: Decimal
    modal_price: Decimal
    max_price: Decimal
    unit: str
    recorded_date: date
    source: str
    source_reference: str | None = None
    fetched_at: datetime | None = None
    is_demo: bool
    age_days: int | None = None
    freshness_status: FreshnessStatus


class MarketplaceCropCardResponse(BaseModel):
    """Public marketplace crop listing card with embedded safe farmer summary."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    crop_name: str
    category: str
    variety: str | None = None
    quantity: Decimal
    initial_quantity: Decimal
    unit: CropUnit
    min_price_per_unit: Decimal
    quality_grade: CropQualityGrade
    harvest_date: date
    available_until: date | None = None
    description: str | None = None
    state: str
    district: str
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    image_urls: list[str] = Field(default_factory=list)
    status: CropStatus
    is_demo: bool
    created_at: datetime
    farmer: PublicFarmerSummary


class MarketplaceCropDetailResponse(MarketplaceCropCardResponse):
    """Detailed active marketplace crop listing with optional mandi price benchmark."""

    updated_at: datetime
    mandi_benchmark: MandiBenchmarkSummary | None = None


class MarketplaceCategorySummary(BaseModel):
    category: str
    listing_count: int
    total_quantity: Decimal
    min_price_per_unit: Decimal
    max_price_per_unit: Decimal


class BuyerDashboardSummaryResponse(BaseModel):
    buyer_name: str
    business_name: str | None = None
    business_type: str | None = None
    preferred_categories: list[str] = Field(default_factory=list)
    available_crop_listings: int
    available_crop_categories: int
    active_farmers: int
    available_crop_quantity: Decimal
    category_breakdown: list[MarketplaceCategorySummary]
    recent_crops: list[MarketplaceCropCardResponse]
