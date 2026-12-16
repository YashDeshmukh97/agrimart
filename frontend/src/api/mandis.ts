import { apiRequest } from './client';

export type FreshnessStatus = 'FRESH' | 'RECENT' | 'STALE' | 'DEMO' | 'UNAVAILABLE';
export type MandiSortBy = 'name_asc' | 'name_desc' | 'newest';
export type MandiPriceSortBy = 'date_desc' | 'date_asc' | 'modal_asc' | 'modal_desc';
export type AlertCondition = 'above' | 'below';

export interface MandiItem {
  id: string;
  name: string;
  market_code: string | null;
  state: string;
  district: string;
  latitude: string | null;
  longitude: string | null;
  operating_days: string;
  is_active: boolean;
  created_at: string;
}

export interface PaginatedMandisResponse {
  items: MandiItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface MandiPriceItem {
  id: string;
  mandi_id: string;
  mandi_name: string;
  market_code: string | null;
  state: string;
  district: string;
  crop_name: string;
  category: string;
  variety: string;
  min_price: string;
  modal_price: string;
  max_price: string;
  unit: string;
  arrival_quantity_tonnes: string | null;
  recorded_date: string;
  source: string;
  source_reference: string | null;
  fetched_at: string | null;
  created_by_id: string | null;
  is_demo: boolean;
  age_days: number | null;
  freshness_status: FreshnessStatus;
  created_at: string;
}

export interface PaginatedMandiPricesResponse {
  items: MandiPriceItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface MandiTrendPoint {
  recorded_date: string;
  mandi_name: string;
  district: string;
  crop_name: string;
  variety: string;
  min_price: string;
  modal_price: string;
  max_price: string;
  unit: string;
  source: string;
  is_demo: boolean;
  freshness_status: FreshnessStatus;
}

export interface MandiComparisonItem {
  mandi_id: string;
  mandi_name: string;
  district: string;
  state: string;
  crop_name: string;
  modal_price: string;
  min_price: string;
  max_price: string;
  unit: string;
  arrival_quantity_tonnes: string | null;
  recorded_date: string;
  source: string;
  is_demo: boolean;
  age_days: number | null;
  freshness_status: FreshnessStatus;
}

export interface MandiPriceSummary {
  data_gov_configured: boolean;
  total_mandis: number;
  total_price_records: number;
  verified_price_records: number;
  freshness_status: FreshnessStatus;
  latest_recorded_date: string | null;
  latest_prices: MandiPriceItem[];
  trend: MandiTrendPoint[];
  comparison: MandiComparisonItem[];
  available_crops: string[];
  available_districts: string[];
}

export interface PriceAlertItem {
  id: string;
  user_id: string;
  mandi_id: string | null;
  mandi_name: string | null;
  crop_name: string;
  variety: string | null;
  state: string | null;
  district: string | null;
  target_price: string;
  condition: AlertCondition;
  note: string | null;
  is_active: boolean;
  last_triggered_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface PriceAlertListResponse {
  items: PriceAlertItem[];
  auto_trigger_active: boolean;
  trigger_status_note: string;
}

export interface PriceAlertCreatePayload {
  mandi_id?: string | null;
  crop_name: string;
  variety?: string | null;
  state?: string | null;
  district?: string | null;
  target_price: number;
  condition: AlertCondition;
  note?: string | null;
}

export interface PriceAlertUpdatePayload {
  is_active?: boolean;
  target_price?: number;
  condition?: AlertCondition;
  note?: string | null;
}

export function listMandis(
  params: {
    search?: string;
    state?: string;
    district?: string;
    is_active?: boolean;
    sort_by?: MandiSortBy;
    page?: number;
    page_size?: number;
  } = {}
): Promise<PaginatedMandisResponse> {
  const qs = new URLSearchParams();
  if (params.search && params.search.trim()) qs.set('search', params.search.trim());
  if (params.state && params.state.trim()) qs.set('state', params.state.trim());
  if (params.district && params.district.trim()) qs.set('district', params.district.trim());
  if (typeof params.is_active === 'boolean') qs.set('is_active', String(params.is_active));
  if (params.sort_by) qs.set('sort_by', params.sort_by);
  if (params.page) qs.set('page', String(params.page));
  if (params.page_size) qs.set('page_size', String(params.page_size));
  const query = qs.toString();
  return apiRequest<PaginatedMandisResponse>(`/mandis${query ? `?${query}` : ''}`);
}

export function listMandiPrices(
  params: {
    crop_name?: string;
    variety?: string;
    mandi_id?: string;
    mandi_name?: string;
    state?: string;
    district?: string;
    date_from?: string;
    date_to?: string;
    include_demo?: boolean;
    freshness?: FreshnessStatus;
    sort_by?: MandiPriceSortBy;
    page?: number;
    page_size?: number;
  } = {}
): Promise<PaginatedMandiPricesResponse> {
  const qs = new URLSearchParams();
  if (params.crop_name && params.crop_name.trim()) qs.set('crop_name', params.crop_name.trim());
  if (params.variety && params.variety.trim()) qs.set('variety', params.variety.trim());
  if (params.mandi_id) qs.set('mandi_id', params.mandi_id);
  if (params.mandi_name && params.mandi_name.trim()) qs.set('mandi_name', params.mandi_name.trim());
  if (params.state && params.state.trim()) qs.set('state', params.state.trim());
  if (params.district && params.district.trim()) qs.set('district', params.district.trim());
  if (params.date_from) qs.set('date_from', params.date_from);
  if (params.date_to) qs.set('date_to', params.date_to);
  if (typeof params.include_demo === 'boolean') qs.set('include_demo', String(params.include_demo));
  if (params.freshness) qs.set('freshness', params.freshness);
  if (params.sort_by) qs.set('sort_by', params.sort_by);
  if (params.page) qs.set('page', String(params.page));
  if (params.page_size) qs.set('page_size', String(params.page_size));
  const query = qs.toString();
  return apiRequest<PaginatedMandiPricesResponse>(`/mandi-prices${query ? `?${query}` : ''}`);
}

export function getMandiPriceSummary(
  params: { crop_name?: string; district?: string; include_demo?: boolean } = {}
): Promise<MandiPriceSummary> {
  const qs = new URLSearchParams();
  if (params.crop_name && params.crop_name.trim()) qs.set('crop_name', params.crop_name.trim());
  if (params.district && params.district.trim()) qs.set('district', params.district.trim());
  if (typeof params.include_demo === 'boolean') qs.set('include_demo', String(params.include_demo));
  const query = qs.toString();
  return apiRequest<MandiPriceSummary>(`/mandi-prices/summary${query ? `?${query}` : ''}`);
}

export function listMyPriceAlerts(): Promise<PriceAlertListResponse> {
  return apiRequest<PriceAlertListResponse>('/price-alerts');
}

export function createPriceAlert(payload: PriceAlertCreatePayload): Promise<PriceAlertItem> {
  return apiRequest<PriceAlertItem>('/price-alerts', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updatePriceAlert(
  alertId: string,
  payload: PriceAlertUpdatePayload
): Promise<PriceAlertItem> {
  return apiRequest<PriceAlertItem>(`/price-alerts/${alertId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function deletePriceAlert(alertId: string): Promise<void> {
  return apiRequest<void>(`/price-alerts/${alertId}`, {
    method: 'DELETE',
  });
}
