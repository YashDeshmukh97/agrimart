from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

FreshnessStatus = Literal["FRESH", "RECENT", "STALE", "DEMO", "UNAVAILABLE"]
MandiSortBy = Literal["name_asc", "name_desc", "newest"]
MandiPriceSortBy = Literal["date_desc", "date_asc", "modal_asc", "modal_desc"]
AlertCondition = Literal["above", "below"]


class MandiCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    market_code: str | None = Field(default=None, max_length=40)
    state: str = Field(min_length=2, max_length=80)
    district: str = Field(min_length=2, max_length=80)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    operating_days: str = Field(default="Mon-Sat", min_length=2, max_length=80)
    is_active: bool = True


class MandiResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    market_code: str | None = None
    state: str
    district: str
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    operating_days: str
    is_active: bool
    created_at: datetime


class MandiPriceCreateRequest(BaseModel):
    mandi_id: UUID
    crop_name: str = Field(min_length=2, max_length=100)
    category: str = Field(min_length=2, max_length=60)
    variety: str = Field(default="Standard", min_length=1, max_length=100)
    min_price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    modal_price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    max_price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    unit: Literal["kg", "quintal", "ton"] = "quintal"
    arrival_quantity_tonnes: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    recorded_date: date
    source_reference: str | None = Field(default=None, max_length=255)
    confirmed_verified: bool = False

    @model_validator(mode="after")
    def validate_price_order_and_date(self) -> "MandiPriceCreateRequest":
        if not (self.min_price <= self.modal_price <= self.max_price):
            raise ValueError("Price ordering must satisfy min_price <= modal_price <= max_price.")
        if self.recorded_date > date.today():
            raise ValueError("recorded_date cannot be in the future.")
        return self


class MandiPriceResponse(BaseModel):
    id: UUID
    mandi_id: UUID
    mandi_name: str
    market_code: str | None = None
    state: str
    district: str
    crop_name: str
    category: str
    variety: str
    min_price: Decimal
    modal_price: Decimal
    max_price: Decimal
    unit: str
    arrival_quantity_tonnes: Decimal | None = None
    recorded_date: date
    source: str
    source_reference: str | None = None
    fetched_at: datetime | None = None
    created_by_id: UUID | None = None
    is_demo: bool
    age_days: int | None = None
    freshness_status: FreshnessStatus
    created_at: datetime


class MandiTrendPointResponse(BaseModel):
    recorded_date: date
    mandi_name: str
    district: str
    crop_name: str
    variety: str
    min_price: Decimal
    modal_price: Decimal
    max_price: Decimal
    unit: str
    source: str
    is_demo: bool
    freshness_status: FreshnessStatus


class MandiComparisonItemResponse(BaseModel):
    mandi_id: UUID
    mandi_name: str
    district: str
    state: str
    crop_name: str
    modal_price: Decimal
    min_price: Decimal
    max_price: Decimal
    unit: str
    arrival_quantity_tonnes: Decimal | None = None
    recorded_date: date
    source: str
    is_demo: bool
    age_days: int | None = None
    freshness_status: FreshnessStatus


class MandiPriceSummaryResponse(BaseModel):
    data_gov_configured: bool
    total_mandis: int
    total_price_records: int
    verified_price_records: int
    freshness_status: FreshnessStatus
    latest_recorded_date: date | None = None
    latest_prices: list[MandiPriceResponse]
    trend: list[MandiTrendPointResponse]
    comparison: list[MandiComparisonItemResponse]
    available_crops: list[str]
    available_districts: list[str]


class PriceAlertCreateRequest(BaseModel):
    mandi_id: UUID | None = None
    crop_name: str = Field(min_length=2, max_length=100)
    variety: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=80)
    district: str | None = Field(default=None, max_length=80)
    target_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    condition: AlertCondition
    note: str | None = Field(default=None, max_length=300)


class PriceAlertUpdateRequest(BaseModel):
    mandi_id: UUID | None = None
    crop_name: str | None = Field(default=None, min_length=2, max_length=100)
    variety: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=80)
    district: str | None = Field(default=None, max_length=80)
    target_price: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    condition: AlertCondition | None = None
    note: str | None = Field(default=None, max_length=300)
    is_active: bool | None = None


class PriceAlertResponse(BaseModel):
    id: UUID
    user_id: UUID
    mandi_id: UUID | None = None
    mandi_name: str | None = None
    crop_name: str
    variety: str | None = None
    state: str | None = None
    district: str | None = None
    target_price: Decimal
    condition: AlertCondition
    note: str | None = None
    is_active: bool
    last_triggered_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PriceAlertListResponse(BaseModel):
    items: list[PriceAlertResponse]
    auto_trigger_active: bool = False
    trigger_status_note: str


class CSVImportRowReport(BaseModel):
    row_number: int
    status: Literal["valid", "inserted", "updated", "skipped_duplicate", "skipped_older", "error"]
    mandi_name: str | None = None
    crop_name: str | None = None
    recorded_date: str | None = None
    message: str


class CSVImportSummaryResponse(BaseModel):
    dry_run: bool
    confirmed_verified: bool
    source: str
    total_rows: int
    valid_rows: int
    inserted_count: int
    updated_count: int
    skipped_duplicate_count: int
    skipped_older_count: int
    error_count: int
    rows: list[CSVImportRowReport]


class DataGovSyncRequest(BaseModel):
    state: str | None = Field(default=None, max_length=80)
    district: str | None = Field(default=None, max_length=80)
    commodity: str | None = Field(default=None, max_length=100)
    max_pages: int = Field(default=3, ge=1, le=20)
    page_limit: int = Field(default=50, ge=1, le=200)


class DataGovSyncResponse(BaseModel):
    dataset_id: str
    source: str
    fetched_at: datetime
    pages_fetched: int
    records_received: int
    inserted_count: int
    updated_count: int
    skipped_duplicate_count: int
    skipped_older_count: int
    skipped_invalid_count: int
