from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.schemas.common import PaginatedResponse

DemandSortBy = Literal["demand_score", "bids_desc", "orders_desc", "price_desc", "recent"]


class UnitVolumeResponse(BaseModel):
    unit: str
    quantity: Decimal


class DemandOverviewResponse(BaseModel):
    period_days: int
    date_from: date
    date_to: date
    qualifying_active_buyers: int
    registered_buyers_count: int
    open_bid_count: int
    confirmed_order_count: int
    bid_volume_by_unit: list[UnitVolumeResponse]
    order_volume_by_unit: list[UnitVolumeResponse]
    eligible_supply_listings: int
    data_sufficient: bool
    calculation_note: str


class CropDemandRowResponse(BaseModel):
    crop_name: str
    category: str
    variety: str
    unit: str
    open_bid_count: int
    open_bid_quantity: Decimal
    avg_bid_price: Decimal | None = None
    active_bid_buyers: int
    confirmed_order_count: int
    confirmed_order_quantity: Decimal
    avg_order_price: Decimal | None = None
    active_order_buyers: int
    distinct_active_buyers: int
    matching_supply_listings: int
    demand_supply_ratio: float | None = None
    latest_activity_at: datetime | None = None


class CategoryDemandResponse(BaseModel):
    category: str
    open_bid_count: int
    confirmed_order_count: int
    distinct_active_buyers: int
    preferred_buyer_profiles: int
    bid_volume_by_unit: list[UnitVolumeResponse]
    order_volume_by_unit: list[UnitVolumeResponse]


class LocationDemandResponse(BaseModel):
    state: str
    district: str
    open_bid_count: int
    confirmed_order_count: int
    distinct_active_buyers: int
    registered_buyer_profiles: int
    top_crops: list[str]


class DemandTrendPointResponse(BaseModel):
    date: str
    open_bid_count: int
    confirmed_order_count: int
    active_buyers: int


class BuyerPreferenceSummaryResponse(BaseModel):
    category: str
    buyer_count: int
    business_types: list[str]
    top_states: list[str]


class RecentDemandActivityResponse(BaseModel):
    signal_type: Literal["open_bid", "confirmed_order"]
    crop_name: str
    category: str
    variety: str
    quantity: Decimal
    unit: str
    price_per_unit: Decimal
    state: str
    district: str
    buyer_business_type: str | None = None
    occurred_at: datetime


class FarmerDemandMatchResponse(BaseModel):
    crop_name: str
    category: str
    unit: str
    match_reason: Literal["active_listing_match", "profile_crop_match", "district_market_match"]
    open_bid_count: int
    open_bid_quantity: Decimal
    confirmed_order_count: int
    confirmed_order_quantity: Decimal
    distinct_active_buyers: int
    avg_bid_price: Decimal | None = None
    avg_order_price: Decimal | None = None


class DemandAvailableFiltersResponse(BaseModel):
    categories: list[str]
    states: list[str]
    districts: list[str]


class BuyerDemandInsightsResponse(BaseModel):
    overview: DemandOverviewResponse
    crop_demands: PaginatedResponse[CropDemandRowResponse]
    popular_categories: list[CategoryDemandResponse]
    location_distribution: list[LocationDemandResponse]
    trend: list[DemandTrendPointResponse]
    buyer_preferences: list[BuyerPreferenceSummaryResponse]
    recent_activity: list[RecentDemandActivityResponse]
    farmer_matches: list[FarmerDemandMatchResponse]
    available_filters: DemandAvailableFiltersResponse


class FarmerDemandSummaryResponse(BaseModel):
    overview: DemandOverviewResponse
    top_categories: list[CategoryDemandResponse]
    farmer_matches: list[FarmerDemandMatchResponse]
    has_sufficient_data: bool
