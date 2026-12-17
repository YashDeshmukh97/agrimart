from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CropUnit = Literal["kg", "quintal", "ton"]
CropQualityGrade = Literal["A", "B", "C", "organic"]
CropStatus = Literal[
    "draft", "active", "in_pool", "reserved", "sold", "expired", "archived"
]
FarmerEditableStatus = Literal["draft", "active", "archived"]
CropArchiveReason = Literal["manual", "historical_records", "admin_moderation"]


def _validate_image_urls(urls: list[str]) -> list[str]:
    cleaned: list[str] = []
    for raw in urls:
        url = raw.strip()
        if not url:
            continue
        is_http = url.startswith("https://") or url.startswith("http://")
        is_local_upload = url.startswith("/api/v1/crops/uploads/") and ".." not in url
        if not (is_http or is_local_upload):
            raise ValueError(
                "Image URLs must start with http://, https://, or /api/v1/crops/uploads/."
            )
        if len(url) > 1000:
            raise ValueError("Image URL exceeds maximum length of 1000 characters.")
        cleaned.append(url)
    return cleaned


class CropBasePayload(BaseModel):
    crop_name: str = Field(min_length=2, max_length=100)
    category: str = Field(min_length=2, max_length=60)
    variety: str | None = Field(default=None, max_length=100)
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    unit: CropUnit
    min_price_per_unit: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    quality_grade: CropQualityGrade
    harvest_date: date
    available_until: date | None = None
    description: str | None = Field(default=None, max_length=2000)
    state: str = Field(min_length=2, max_length=80)
    district: str = Field(min_length=2, max_length=80)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    image_urls: list[str] = Field(default_factory=list, max_length=5)

    @field_validator("image_urls")
    @classmethod
    def check_image_urls(cls, value: list[str]) -> list[str]:
        return _validate_image_urls(value)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.available_until is not None and self.available_until < self.harvest_date:
            raise ValueError("available_until cannot be earlier than harvest_date.")
        return self


class CropCreateRequest(CropBasePayload):
    status: Literal["draft", "active"] = "active"


class CropUpdateRequest(CropBasePayload):
    pass


class CropStatusUpdateRequest(BaseModel):
    status: FarmerEditableStatus


class CropListingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    farmer_id: UUID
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
    archive_reason: CropArchiveReason | None = None
    archived_at: datetime | None = None
    moderation_note: str | None = None
    is_demo: bool
    created_at: datetime
    updated_at: datetime


class CropImageUploadResponse(BaseModel):
    url: str
    content_type: str
    size_bytes: int


class FarmerDashboardCategoryStat(BaseModel):
    category: str
    listing_count: int
    total_quantity: Decimal
    estimated_value: Decimal


class FarmerDashboardSummaryResponse(BaseModel):
    total_listings: int
    active_listings: int
    draft_listings: int
    archived_or_sold_listings: int
    estimated_active_value: Decimal
    incoming_open_bids: int
    active_pool_memberships: int
    active_orders_count: int
    completed_orders_value: Decimal
    category_breakdown: list[FarmerDashboardCategoryStat]
    recent_listings: list[CropListingResponse]
