import { CropQualityGrade, CropStatus, CropUnit, VerificationStatus } from '../types';
import { apiRequest } from './client';
import { PublicFarmerSummary } from './marketplace';

export type BidStatus =
  | 'pending'
  | 'countered'
  | 'accepted'
  | 'rejected'
  | 'withdrawn'
  | 'expired';

export type NegotiationAction = 'offer' | 'counter' | 'accept' | 'reject' | 'withdraw';
export type BidActorRole = 'buyer' | 'farmer';

export interface PublicBuyerSummary {
  display_name: string;
  business_name: string | null;
  business_type: string | null;
  district: string;
  state: string;
  verification_status: VerificationStatus;
}

export interface BidCropSummary {
  id: string;
  crop_name: string;
  category: string;
  variety: string | null;
  unit: CropUnit;
  asking_price_per_unit: string;
  available_quantity: string;
  quality_grade: CropQualityGrade;
  status: CropStatus;
  district: string;
  state: string;
  image_urls: string[];
  is_demo: boolean;
}

export interface BidNegotiationEvent {
  id: string;
  bid_id: string;
  actor_role: BidActorRole;
  actor_name: string;
  is_self: boolean;
  action: NegotiationAction;
  proposed_price_per_unit: string;
  proposed_quantity: string;
  note: string | null;
  created_at: string;
}

export interface BidSummary {
  id: string;
  status: BidStatus;
  last_actor_role: BidActorRole;
  offered_price_per_unit: string;
  quantity_requested: string;
  total_amount: string;
  message: string | null;
  awaiting_order_processing: boolean;
  order_id: string | null;
  order_number: string | null;
  expires_at: string | null;
  created_at: string;
  updated_at: string;
  crop: BidCropSummary;
  farmer: PublicFarmerSummary;
  buyer: PublicBuyerSummary;
  latest_negotiation_id: string | null;
}

export interface BidDetail extends BidSummary {
  negotiation_history: BidNegotiationEvent[];
}

export interface PaginatedBidsResponse {
  items: BidSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PlaceBidPayload {
  listing_id: string;
  offered_price_per_unit: number;
  quantity_requested: number;
  message?: string | null;
}

export interface CounterofferPayload {
  proposed_price_per_unit: number;
  proposed_quantity?: number | null;
  message?: string | null;
}

export interface BidQueryParams {
  status?: string;
  search?: string;
  page?: number;
  page_size?: number;
}

function buildBidQuery(params: BidQueryParams): string {
  const qs = new URLSearchParams();
  if (params.status && params.status !== 'all') qs.set('status', params.status);
  if (params.search && params.search.trim()) qs.set('search', params.search.trim());
  if (params.page) qs.set('page', String(params.page));
  if (params.page_size) qs.set('page_size', String(params.page_size));
  const str = qs.toString();
  return str ? `?${str}` : '';
}

export function placeBid(payload: PlaceBidPayload): Promise<BidDetail> {
  return apiRequest<BidDetail>('/bids', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function getMyBuyerBids(params: BidQueryParams = {}): Promise<PaginatedBidsResponse> {
  return apiRequest<PaginatedBidsResponse>(`/bids/my${buildBidQuery(params)}`);
}

export function getBuyerBidDetail(bidId: string): Promise<BidDetail> {
  return apiRequest<BidDetail>(`/bids/${bidId}`);
}

export function withdrawBuyerBid(bidId: string, message?: string | null): Promise<BidDetail> {
  return apiRequest<BidDetail>(`/bids/${bidId}/withdraw`, {
    method: 'POST',
    body: JSON.stringify({ message: message || null }),
  });
}

export function submitBuyerCounteroffer(
  bidId: string,
  payload: CounterofferPayload
): Promise<BidDetail> {
  return apiRequest<BidDetail>(`/bids/${bidId}/counteroffers`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function acceptFarmerCounteroffer(
  bidId: string,
  negotiationId: string,
  message?: string | null
): Promise<BidDetail> {
  return apiRequest<BidDetail>(`/bids/${bidId}/counteroffers/${negotiationId}/accept`, {
    method: 'POST',
    body: JSON.stringify({ message: message || null }),
  });
}

export function rejectFarmerCounteroffer(
  bidId: string,
  negotiationId: string,
  message?: string | null
): Promise<BidDetail> {
  return apiRequest<BidDetail>(`/bids/${bidId}/counteroffers/${negotiationId}/reject`, {
    method: 'POST',
    body: JSON.stringify({ message: message || null }),
  });
}

export function getBidHistory(bidId: string): Promise<BidNegotiationEvent[]> {
  return apiRequest<BidNegotiationEvent[]>(`/bids/${bidId}/history`);
}

export function getFarmerIncomingBids(
  params: BidQueryParams = {}
): Promise<PaginatedBidsResponse> {
  return apiRequest<PaginatedBidsResponse>(`/farmer/bids${buildBidQuery(params)}`);
}

export function getFarmerBidDetail(bidId: string): Promise<BidDetail> {
  return apiRequest<BidDetail>(`/farmer/bids/${bidId}`);
}

export function acceptBidAsFarmer(bidId: string, message?: string | null): Promise<BidDetail> {
  return apiRequest<BidDetail>(`/farmer/bids/${bidId}/accept`, {
    method: 'POST',
    body: JSON.stringify({ message: message || null }),
  });
}

export function rejectBidAsFarmer(bidId: string, message?: string | null): Promise<BidDetail> {
  return apiRequest<BidDetail>(`/farmer/bids/${bidId}/reject`, {
    method: 'POST',
    body: JSON.stringify({ message: message || null }),
  });
}

export function submitFarmerCounteroffer(
  bidId: string,
  payload: CounterofferPayload
): Promise<BidDetail> {
  return apiRequest<BidDetail>(`/farmer/bids/${bidId}/counteroffers`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}
