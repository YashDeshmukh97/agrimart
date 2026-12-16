import { CropQualityGrade, CropStatus, CropUnit, VerificationStatus } from '../types';
import { apiRequest } from './client';
import { FreshnessStatus } from './mandis';

export type MarketplaceSortBy =
  | 'newest'
  | 'oldest'
  | 'price_asc'
  | 'price_desc'
  | 'quantity_desc'
  | 'quantity_asc';

export interface PublicFarmerSummary {
  display_name: string;
  farm_name: string | null;
  village_or_city: string | null;
  district: string;
  state: string;
  verification_status: VerificationStatus;
  farm_size_acres: string | null;
  primary_crops: string[];
}

export interface MandiBenchmarkSummary {
  mandi_name: string;
  district: string;
  state: string;
  min_price: string;
  modal_price: string;
  max_price: string;
  unit: string;
  recorded_date: string;
  source: string;
  source_reference: string | null;
  fetched_at: string | null;
  is_demo: boolean;
  age_days: number | null;
  freshness_status: FreshnessStatus;
}

export interface MarketplaceCropCard {
  id: string;
  crop_name: string;
  category: string;
  variety: string | null;
  quantity: string;
  initial_quantity: string;
  unit: CropUnit;
  min_price_per_unit: string;
  quality_grade: CropQualityGrade;
  harvest_date: string;
  available_until: string | null;
  description: string | null;
  state: string;
  district: string;
  latitude: string | null;
  longitude: string | null;
  image_urls: string[];
  status: CropStatus;
  is_demo: boolean;
  created_at: string;
  farmer: PublicFarmerSummary;
}

export interface MarketplaceCropDetail extends MarketplaceCropCard {
  updated_at: string;
  mandi_benchmark: MandiBenchmarkSummary | null;
}

export interface PaginatedMarketplaceCrops {
  items: MarketplaceCropCard[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface MarketplaceCategorySummary {
  category: string;
  listing_count: number;
  total_quantity: string;
  min_price_per_unit: string;
  max_price_per_unit: string;
}

export interface BuyerDashboardSummary {
  buyer_name: string;
  business_name: string | null;
  business_type: string | null;
  preferred_categories: string[];
  available_crop_listings: number;
  available_crop_categories: number;
  active_farmers: number;
  available_crop_quantity: string;
  category_breakdown: MarketplaceCategorySummary[];
  recent_crops: MarketplaceCropCard[];
}

export interface MarketplaceQueryParams {
  search?: string;
  category?: string;
  min_price?: string;
  max_price?: string;
  min_quantity?: string;
  max_quantity?: string;
  location?: string;
  harvest_from?: string;
  harvest_to?: string;
  sort_by?: MarketplaceSortBy;
  page?: number;
  page_size?: number;
}

export function getBuyerDashboardSummary(): Promise<BuyerDashboardSummary> {
  return apiRequest<BuyerDashboardSummary>('/buyer/dashboard/summary');
}

export function getBuyerRecentCrops(limit = 6): Promise<MarketplaceCropCard[]> {
  return apiRequest<MarketplaceCropCard[]>(`/buyer/dashboard/recent-crops?limit=${limit}`);
}

export function getMarketplaceCrops(
  params: MarketplaceQueryParams = {}
): Promise<PaginatedMarketplaceCrops> {
  const qs = new URLSearchParams();
  if (params.search && params.search.trim()) qs.set('search', params.search.trim());
  if (params.category && params.category !== 'all') qs.set('category', params.category);
  if (params.min_price && params.min_price.trim()) qs.set('min_price', params.min_price.trim());
  if (params.max_price && params.max_price.trim()) qs.set('max_price', params.max_price.trim());
  if (params.min_quantity && params.min_quantity.trim()) {
    qs.set('min_quantity', params.min_quantity.trim());
  }
  if (params.max_quantity && params.max_quantity.trim()) {
    qs.set('max_quantity', params.max_quantity.trim());
  }
  if (params.location && params.location.trim()) qs.set('location', params.location.trim());
  if (params.harvest_from) qs.set('harvest_from', params.harvest_from);
  if (params.harvest_to) qs.set('harvest_to', params.harvest_to);
  if (params.sort_by) qs.set('sort_by', params.sort_by);
  if (params.page) qs.set('page', String(params.page));
  if (params.page_size) qs.set('page_size', String(params.page_size));

  const queryString = qs.toString();
  return apiRequest<PaginatedMarketplaceCrops>(
    `/marketplace/crops${queryString ? `?${queryString}` : ''}`
  );
}

export function getMarketplaceCropDetail(cropId: string): Promise<MarketplaceCropDetail> {
  return apiRequest<MarketplaceCropDetail>(`/marketplace/crops/${cropId}`);
}

export function getMarketplaceCategories(): Promise<MarketplaceCategorySummary[]> {
  return apiRequest<MarketplaceCategorySummary[]>('/marketplace/categories');
}
