import { CropQualityGrade, CropUnit } from '../types';
import { PublicBuyerSummary } from './bids';
import { apiRequest } from './client';

export type PoolUnit = 'kg' | 'quintal' | 'ton';

export type PoolStatus =
  | 'draft'
  | 'open'
  | 'target_reached'
  | 'locked'
  | 'bidding'
  | 'bid_accepted'
  | 'order_created'
  | 'completed'
  | 'sold'
  | 'cancelled'
  | 'expired';

export type PoolModerationStatus =
  | 'clear'
  | 'flagged'
  | 'under_review'
  | 'archived_by_admin';

export type PoolMemberStatus = 'joined' | 'confirmed' | 'withdrawn';

export type AllocationPayoutStatus =
  | 'pending_settlement'
  | 'ready_for_manual_payout'
  | 'settled_manually'
  | 'cancelled';

export type PoolSortBy =
  | 'newest'
  | 'target_desc'
  | 'fill_desc'
  | 'deadline_asc'
  | 'price_asc';

export interface PublicPoolMemberItem {
  id: string;
  pool_id: string;
  farmer_id: string | null;
  listing_id: string | null;
  farmer_display_name: string;
  village_or_city: string | null;
  district: string;
  state: string;
  verification_status: string;
  contributed_quantity: string;
  allocated_quantity: string;
  share_percentage: string;
  status: PoolMemberStatus;
  joined_at: string;
  withdrawn_at: string | null;
  withdrawal_reason: string | null;
  is_self: boolean;
}

export interface PoolBidItem {
  id: string;
  pool_id: string;
  status: string;
  offered_price_per_unit: string;
  quantity_requested: string;
  total_amount: string;
  message: string | null;
  buyer: PublicBuyerSummary;
  is_own_bid: boolean;
  order_id: string | null;
  order_number: string | null;
  expires_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface PoolLinkedOrderSummary {
  id: string;
  order_number: string;
  bid_id: string | null;
  quantity: string;
  unit: CropUnit;
  agreed_price_per_unit: string;
  total_amount: string;
  status: string;
  payment_status: string;
  delivery_district: string;
  delivery_state: string;
  origin_districts: string[];
  created_at: string;
}

export interface GroupOrderAllocationItem {
  id: string;
  order_id: string;
  order_number: string | null;
  order_status: string | null;
  pool_id: string;
  pool_title: string | null;
  member_id: string;
  farmer_id: string;
  farmer_name: string;
  farmer_district: string;
  farmer_state: string;
  crop_listing_id: string | null;
  crop_name: string;
  unit: CropUnit;
  contributed_quantity_snapshot: string;
  allocated_quantity: string;
  allocation_share_percentage: string;
  agreed_price_per_unit: string;
  allocated_amount: string;
  buyer_payment_status: string | null;
  payout_status: AllocationPayoutStatus;
  settlement_reference: string | null;
  settled_at: string | null;
  pickup_state: string;
  pickup_district: string;
  pickup_location_note: string | null;
  created_at: string;
  updated_at: string;
}

export interface GroupPoolSummary {
  id: string;
  creator_id: string;
  creator_name: string;
  title: string;
  description: string | null;
  crop_name: string;
  category: string | null;
  variety: string | null;
  quality_grade: CropQualityGrade;
  target_quantity: string;
  current_quantity: string;
  allocated_quantity: string;
  remaining_capacity: string;
  available_for_order: string;
  fill_percentage: string;
  unit: CropUnit;
  target_price_per_unit: string;
  state: string;
  district: string;
  status: PoolStatus;
  moderation_status: PoolModerationStatus;
  moderation_reason: string | null;
  deadline_at: string;
  member_count: number;
  active_bids_count: number;
  order_count: number;
  viewer_is_creator: boolean;
  viewer_is_member: boolean;
  viewer_contributed_quantity: string;
  is_demo: boolean;
  created_at: string;
  updated_at: string;
}

export interface GroupPoolDetail extends GroupPoolSummary {
  members: PublicPoolMemberItem[];
  bids: PoolBidItem[];
  orders: PoolLinkedOrderSummary[];
  allocations: GroupOrderAllocationItem[];
  multi_origin_districts: string[];
  manual_settlement_notice: string;
}

export interface PaginatedPoolsResponse {
  items: GroupPoolSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PaginatedAllocationsResponse {
  items: GroupOrderAllocationItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PoolCreatePayload {
  title: string;
  description?: string | null;
  crop_name: string;
  category: string;
  variety?: string | null;
  quality_grade: CropQualityGrade;
  target_quantity: number;
  unit: PoolUnit;
  target_price_per_unit: number;
  state: string;
  district: string;
  deadline_at: string;
  initial_status: 'draft' | 'open';
  initial_listing_id?: string | null;
  initial_contribution_quantity?: number | null;
}

export interface PoolListParams {
  search?: string;
  crop_name?: string;
  category?: string;
  state?: string;
  district?: string;
  status?: PoolStatus;
  open_for_bids?: boolean;
  sort_by?: PoolSortBy;
  page?: number;
  page_size?: number;
}

function buildPoolQuery(params: PoolListParams = {}): string {
  const sp = new URLSearchParams();
  if (params.search?.trim()) sp.set('search', params.search.trim());
  if (params.crop_name?.trim()) sp.set('crop_name', params.crop_name.trim());
  if (params.category?.trim()) sp.set('category', params.category.trim());
  if (params.state?.trim()) sp.set('state', params.state.trim());
  if (params.district?.trim()) sp.set('district', params.district.trim());
  if (params.status) sp.set('status', params.status);
  if (params.open_for_bids) sp.set('open_for_bids', 'true');
  if (params.sort_by) sp.set('sort_by', params.sort_by);
  if (params.page) sp.set('page', String(params.page));
  if (params.page_size) sp.set('page_size', String(params.page_size));
  const qs = sp.toString();
  return qs ? `?${qs}` : '';
}

export async function listPools(params: PoolListParams = {}): Promise<PaginatedPoolsResponse> {
  return apiRequest<PaginatedPoolsResponse>(`/pools${buildPoolQuery(params)}`);
}

export async function listMyPools(params: {
  status?: PoolStatus;
  page?: number;
  page_size?: number;
} = {}): Promise<PaginatedPoolsResponse> {
  const sp = new URLSearchParams();
  if (params.status) sp.set('status', params.status);
  if (params.page) sp.set('page', String(params.page));
  if (params.page_size) sp.set('page_size', String(params.page_size));
  const qs = sp.toString();
  return apiRequest<PaginatedPoolsResponse>(`/pools/my${qs ? `?${qs}` : ''}`);
}

export async function getPoolDetail(poolId: string): Promise<GroupPoolDetail> {
  return apiRequest<GroupPoolDetail>(`/pools/${poolId}`);
}

export async function createPool(payload: PoolCreatePayload): Promise<GroupPoolDetail> {
  return apiRequest<GroupPoolDetail>('/pools', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function joinPool(
  poolId: string,
  payload: { listing_id: string; contributed_quantity: number }
): Promise<GroupPoolDetail> {
  return apiRequest<GroupPoolDetail>(`/pools/${poolId}/join`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function withdrawFromPool(
  poolId: string,
  reason?: string
): Promise<GroupPoolDetail> {
  return apiRequest<GroupPoolDetail>(`/pools/${poolId}/withdraw`, {
    method: 'POST',
    body: JSON.stringify(reason ? { reason } : {}),
  });
}

export async function openPool(poolId: string): Promise<GroupPoolDetail> {
  return apiRequest<GroupPoolDetail>(`/pools/${poolId}/open`, { method: 'POST' });
}

export async function lockPool(poolId: string): Promise<GroupPoolDetail> {
  return apiRequest<GroupPoolDetail>(`/pools/${poolId}/lock`, { method: 'POST' });
}

export async function openPoolBidding(poolId: string): Promise<GroupPoolDetail> {
  return apiRequest<GroupPoolDetail>(`/pools/${poolId}/open-bidding`, { method: 'POST' });
}

export async function cancelPool(poolId: string, reason?: string): Promise<GroupPoolDetail> {
  return apiRequest<GroupPoolDetail>(`/pools/${poolId}/cancel`, {
    method: 'POST',
    body: JSON.stringify(reason ? { reason } : {}),
  });
}

export async function completePool(poolId: string): Promise<GroupPoolDetail> {
  return apiRequest<GroupPoolDetail>(`/pools/${poolId}/complete`, { method: 'POST' });
}

export async function placePoolBid(
  poolId: string,
  payload: { offered_price_per_unit: number; quantity_requested?: number; message?: string }
): Promise<GroupPoolDetail> {
  return apiRequest<GroupPoolDetail>(`/pools/${poolId}/bids`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updatePoolBid(
  poolId: string,
  bidId: string,
  payload: { offered_price_per_unit?: number; quantity_requested?: number; message?: string }
): Promise<GroupPoolDetail> {
  return apiRequest<GroupPoolDetail>(`/pools/${poolId}/bids/${bidId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export async function withdrawPoolBid(poolId: string, bidId: string): Promise<GroupPoolDetail> {
  return apiRequest<GroupPoolDetail>(`/pools/${poolId}/bids/${bidId}/withdraw`, {
    method: 'POST',
  });
}

export async function acceptPoolBid(
  poolId: string,
  bidId: string,
  payload?: {
    delivery_address?: string;
    delivery_district?: string;
    delivery_state?: string;
    logistics_notes?: string;
  }
): Promise<GroupPoolDetail> {
  return apiRequest<GroupPoolDetail>(`/pools/${poolId}/bids/${bidId}/accept`, {
    method: 'POST',
    body: JSON.stringify(payload ?? {}),
  });
}

export async function listMyAllocations(params: {
  payout_status?: AllocationPayoutStatus;
  page?: number;
  page_size?: number;
} = {}): Promise<PaginatedAllocationsResponse> {
  const sp = new URLSearchParams();
  if (params.payout_status) sp.set('payout_status', params.payout_status);
  if (params.page) sp.set('page', String(params.page));
  if (params.page_size) sp.set('page_size', String(params.page_size));
  const qs = sp.toString();
  return apiRequest<PaginatedAllocationsResponse>(`/pools/allocations/my${qs ? `?${qs}` : ''}`);
}

export async function adminListPools(params: {
  moderation_status?: PoolModerationStatus;
  status?: PoolStatus;
  search?: string;
  page?: number;
  page_size?: number;
} = {}): Promise<PaginatedPoolsResponse> {
  const sp = new URLSearchParams();
  if (params.moderation_status) sp.set('moderation_status', params.moderation_status);
  if (params.status) sp.set('status', params.status);
  if (params.search?.trim()) sp.set('search', params.search.trim());
  if (params.page) sp.set('page', String(params.page));
  if (params.page_size) sp.set('page_size', String(params.page_size));
  const qs = sp.toString();
  return apiRequest<PaginatedPoolsResponse>(`/admin/pools${qs ? `?${qs}` : ''}`);
}

export async function adminModeratePool(
  poolId: string,
  payload: { moderation_status: PoolModerationStatus; moderation_reason?: string }
): Promise<GroupPoolDetail> {
  return apiRequest<GroupPoolDetail>(`/admin/pools/${poolId}/moderate`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function adminListAllocations(params: {
  payout_status?: AllocationPayoutStatus;
  pool_id?: string;
  page?: number;
  page_size?: number;
} = {}): Promise<PaginatedAllocationsResponse> {
  const sp = new URLSearchParams();
  if (params.payout_status) sp.set('payout_status', params.payout_status);
  if (params.pool_id) sp.set('pool_id', params.pool_id);
  if (params.page) sp.set('page', String(params.page));
  if (params.page_size) sp.set('page_size', String(params.page_size));
  const qs = sp.toString();
  return apiRequest<PaginatedAllocationsResponse>(`/admin/pools/allocations${qs ? `?${qs}` : ''}`);
}

export async function adminSettleAllocation(
  allocationId: string,
  payload: { settlement_reference: string; settlement_note?: string }
): Promise<GroupOrderAllocationItem> {
  return apiRequest<GroupOrderAllocationItem>(`/admin/pools/allocations/${allocationId}/settle`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}
