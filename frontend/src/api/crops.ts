import { CropQualityGrade, CropStatus, CropUnit } from '../types';
import { apiRequest } from './client';

export interface CropListing {
  id: string;
  farmer_id: string;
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
  archive_reason?: 'manual' | 'historical_records' | 'admin_moderation' | null;
  archived_at?: string | null;
  moderation_note: string | null;
  is_demo: boolean;
  created_at: string;
  updated_at: string;
}

export interface PaginatedCropsResponse {
  items: CropListing[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface CropCreatePayload {
  crop_name: string;
  category: string;
  variety?: string | null;
  quantity: number;
  unit: CropUnit;
  min_price_per_unit: number;
  quality_grade: CropQualityGrade;
  harvest_date: string;
  available_until?: string | null;
  description?: string | null;
  state: string;
  district: string;
  latitude?: number | null;
  longitude?: number | null;
  image_urls?: string[];
  status: 'draft' | 'active';
}

export type CropUpdatePayload = Omit<CropCreatePayload, 'status'>;

export interface FarmerDashboardCategoryStat {
  category: string;
  listing_count: number;
  total_quantity: string;
  estimated_value: string;
}

export interface FarmerDashboardSummary {
  total_listings: number;
  active_listings: number;
  draft_listings: number;
  archived_or_sold_listings: number;
  estimated_active_value: string;
  incoming_open_bids: number;
  active_pool_memberships: number;
  active_orders_count: number;
  completed_orders_value: string;
  category_breakdown: FarmerDashboardCategoryStat[];
  recent_listings: CropListing[];
}

export interface MyCropsQueryParams {
  q?: string;
  category?: string;
  status?: string;
  page?: number;
  page_size?: number;
}

export function getFarmerDashboardSummary(): Promise<FarmerDashboardSummary> {
  return apiRequest<FarmerDashboardSummary>('/crops/dashboard/summary');
}

export function getMyCrops(params: MyCropsQueryParams = {}): Promise<PaginatedCropsResponse> {
  const search = new URLSearchParams();
  if (params.q && params.q.trim()) search.set('q', params.q.trim());
  if (params.category && params.category !== 'all') search.set('category', params.category);
  if (params.status && params.status !== 'all') search.set('status', params.status);
  if (params.page) search.set('page', String(params.page));
  if (params.page_size) search.set('page_size', String(params.page_size));

  const qs = search.toString();
  return apiRequest<PaginatedCropsResponse>(`/crops/my${qs ? `?${qs}` : ''}`);
}

export interface CropImageUploadResponse {
  url: string;
  content_type: string;
  size_bytes: number;
}

export function uploadCropImage(file: File): Promise<CropImageUploadResponse> {
  const formData = new FormData();
  formData.append('file', file);
  return apiRequest<CropImageUploadResponse>('/crops/upload-image', {
    method: 'POST',
    body: formData,
  });
}

export function createCrop(payload: CropCreatePayload): Promise<CropListing> {
  return apiRequest<CropListing>('/crops', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateCrop(cropId: string, payload: CropUpdatePayload): Promise<CropListing> {
  return apiRequest<CropListing>(`/crops/${cropId}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function updateCropStatus(
  cropId: string,
  status: 'draft' | 'active' | 'archived'
): Promise<CropListing> {
  return apiRequest<CropListing>(`/crops/${cropId}/status`, {
    method: 'PATCH',
    body: JSON.stringify({ status }),
  });
}

export function deleteCrop(cropId: string): Promise<{ message: string }> {
  return apiRequest<{ message: string }>(`/crops/${cropId}`, {
    method: 'DELETE',
  });
}
