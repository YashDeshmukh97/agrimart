import { apiRequest } from './client';

export type DemandSortBy =
  | 'demand_score'
  | 'bids_desc'
  | 'orders_desc'
  | 'price_desc'
  | 'recent';

export interface UnitVolumeItem {
  unit: string;
  quantity: string | number;
}

export interface DemandOverview {
  period_days: number;
  date_from: string;
  date_to: string;
  qualifying_active_buyers: number;
  registered_buyers_count: number;
  open_bid_count: number;
  confirmed_order_count: number;
  bid_volume_by_unit: UnitVolumeItem[];
  order_volume_by_unit: UnitVolumeItem[];
  eligible_supply_listings: number;
  data_sufficient: boolean;
  calculation_note: string;
}

export interface CropDemandRow {
  crop_name: string;
  category: string;
  variety: string;
  unit: string;
  open_bid_count: number;
  open_bid_quantity: string | number;
  avg_bid_price: string | number | null;
  active_bid_buyers: number;
  confirmed_order_count: number;
  confirmed_order_quantity: string | number;
  avg_order_price: string | number | null;
  active_order_buyers: number;
  distinct_active_buyers: number;
  matching_supply_listings: number;
  demand_supply_ratio: number | null;
  latest_activity_at: string | null;
}

export interface CategoryDemandItem {
  category: string;
  open_bid_count: number;
  confirmed_order_count: number;
  distinct_active_buyers: number;
  preferred_buyer_profiles: number;
  bid_volume_by_unit: UnitVolumeItem[];
  order_volume_by_unit: UnitVolumeItem[];
}

export interface LocationDemandItem {
  state: string;
  district: string;
  open_bid_count: number;
  confirmed_order_count: number;
  distinct_active_buyers: number;
  registered_buyer_profiles: number;
  top_crops: string[];
}

export interface DemandTrendPoint {
  date: string;
  open_bid_count: number;
  confirmed_order_count: number;
  active_buyers: number;
}

export interface BuyerPreferenceSummary {
  category: string;
  buyer_count: number;
  business_types: string[];
  top_states: string[];
}

export interface RecentDemandActivityItem {
  signal_type: 'open_bid' | 'confirmed_order';
  crop_name: string;
  category: string;
  variety: string;
  quantity: string | number;
  unit: string;
  price_per_unit: string | number;
  state: string;
  district: string;
  buyer_business_type: string | null;
  occurred_at: string;
}

export interface FarmerDemandMatch {
  crop_name: string;
  category: string;
  unit: string;
  match_reason: 'active_listing_match' | 'profile_crop_match' | 'district_market_match';
  open_bid_count: number;
  open_bid_quantity: string | number;
  confirmed_order_count: number;
  confirmed_order_quantity: string | number;
  distinct_active_buyers: number;
  avg_bid_price: string | number | null;
  avg_order_price: string | number | null;
}

export interface DemandAvailableFilters {
  categories: string[];
  states: string[];
  districts: string[];
}

export interface PaginatedCropDemandsResponse {
  items: CropDemandRow[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface BuyerDemandInsightsResponse {
  overview: DemandOverview;
  crop_demands: PaginatedCropDemandsResponse;
  popular_categories: CategoryDemandItem[];
  location_distribution: LocationDemandItem[];
  trend: DemandTrendPoint[];
  buyer_preferences: BuyerPreferenceSummary[];
  recent_activity: RecentDemandActivityItem[];
  farmer_matches: FarmerDemandMatch[];
  available_filters: DemandAvailableFilters;
}

export interface FarmerDemandSummaryResponse {
  overview: DemandOverview;
  top_categories: CategoryDemandItem[];
  farmer_matches: FarmerDemandMatch[];
  has_sufficient_data: boolean;
}

export interface DemandQueryParams {
  crop_name?: string;
  category?: string;
  variety?: string;
  state?: string;
  district?: string;
  period_days?: number;
  sort_by?: DemandSortBy;
  page?: number;
  page_size?: number;
}

export async function getBuyerDemandInsights(
  params: DemandQueryParams = {}
): Promise<BuyerDemandInsightsResponse> {
  const qs = new URLSearchParams();
  if (params.crop_name && params.crop_name.trim()) qs.set('crop_name', params.crop_name.trim());
  if (params.category && params.category.trim()) qs.set('category', params.category.trim());
  if (params.variety && params.variety.trim()) qs.set('variety', params.variety.trim());
  if (params.state && params.state.trim()) qs.set('state', params.state.trim());
  if (params.district && params.district.trim()) qs.set('district', params.district.trim());
  if (params.period_days) qs.set('period_days', String(params.period_days));
  if (params.sort_by) qs.set('sort_by', params.sort_by);
  if (params.page) qs.set('page', String(params.page));
  if (params.page_size) qs.set('page_size', String(params.page_size));
  const query = qs.toString();
  return apiRequest<BuyerDemandInsightsResponse>(
    `/demand/insights${query ? `?${query}` : ''}`
  );
}

export async function getFarmerDemandSummary(
  periodDays = 30
): Promise<FarmerDemandSummaryResponse> {
  const qs = new URLSearchParams({ period_days: String(periodDays) });
  return apiRequest<FarmerDemandSummaryResponse>(`/demand/summary?${qs.toString()}`);
}
