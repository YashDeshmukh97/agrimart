import { CropQualityGrade, CropUnit } from '../types';
import { PublicBuyerSummary } from './bids';
import { apiRequest } from './client';
import { PublicFarmerSummary } from './marketplace';
import { GroupOrderAllocationItem } from './pools';

export type OrderStatus =
  | 'placed'
  | 'confirmed'
  | 'processing'
  | 'ready_for_pickup'
  | 'dispatched'
  | 'delivered'
  | 'completed'
  | 'cancelled'
  | 'pending_confirmation'
  | 'packed'
  | 'in_transit'
  | 'disputed';

export type OrderPaymentStatus =
  | 'pending'
  | 'paid'
  | 'failed'
  | 'refund_pending'
  | 'partially_refunded'
  | 'refunded'
  | 'reconciliation_required'
  | 'pending_not_integrated';

export type FarmerNextOrderStatus =
  | 'confirmed'
  | 'processing'
  | 'ready_for_pickup'
  | 'dispatched'
  | 'delivered';

export interface OrderHistoryEvent {
  id: string;
  order_id: string;
  actor_role: 'buyer' | 'farmer' | 'admin';
  actor_name: string;
  is_self: boolean;
  previous_status: string | null;
  new_status: string;
  action: string;
  note: string | null;
  created_at: string;
}

export interface OrderSummary {
  id: string;
  order_number: string;
  bid_id: string | null;
  listing_id: string | null;
  crop_name: string;
  crop_category: string | null;
  crop_variety: string | null;
  crop_quality_grade: CropQualityGrade | null;
  crop_image_urls: string[];
  quantity: string;
  unit: CropUnit;
  agreed_price_per_unit: string;
  total_amount: string;
  status: OrderStatus;
  payment_status: OrderPaymentStatus;
  delivery_address: string;
  delivery_district: string;
  delivery_state: string;
  logistics_notes: string | null;
  inventory_deducted: boolean;
  inventory_restored: boolean;
  cancellation_reason: string | null;
  cancelled_at: string | null;
  confirmed_at: string | null;
  completed_at: string | null;
  can_cancel: boolean;
  is_demo: boolean;
  created_at: string;
  updated_at: string;
  farmer: PublicFarmerSummary | null;
  buyer: PublicBuyerSummary;
  pool_id?: string | null;
  pool_title?: string | null;
  is_group_order?: boolean;
  origin_districts?: string[];
  multi_origin_notice?: string | null;
  my_allocation?: GroupOrderAllocationItem | null;
}

export interface OrderDetail extends OrderSummary {
  history: OrderHistoryEvent[];
}

export interface PaginatedOrdersResponse {
  items: OrderSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ConvertBidToOrderPayload {
  delivery_address?: string | null;
  delivery_district?: string | null;
  delivery_state?: string | null;
  logistics_notes?: string | null;
}

export interface OrderQueryParams {
  status?: string;
  search?: string;
  page?: number;
  page_size?: number;
}

function buildOrderQuery(params: OrderQueryParams): string {
  const qs = new URLSearchParams();
  if (params.status && params.status !== 'all') qs.set('status', params.status);
  if (params.search && params.search.trim()) qs.set('search', params.search.trim());
  if (params.page) qs.set('page', String(params.page));
  if (params.page_size) qs.set('page_size', String(params.page_size));
  const s = qs.toString();
  return s ? `?${s}` : '';
}

export function convertBidToOrder(
  bidId: string,
  payload?: ConvertBidToOrderPayload
): Promise<OrderDetail> {
  return apiRequest<OrderDetail>(`/orders/from-bid/${bidId}`, {
    method: 'POST',
    body: payload ? JSON.stringify(payload) : undefined,
  });
}

export function getMyBuyerOrders(
  params: OrderQueryParams = {}
): Promise<PaginatedOrdersResponse> {
  return apiRequest<PaginatedOrdersResponse>(`/orders/my${buildOrderQuery(params)}`);
}

export function getBuyerOrderDetail(orderId: string): Promise<OrderDetail> {
  return apiRequest<OrderDetail>(`/orders/${orderId}`);
}

export function cancelOrder(orderId: string, reason?: string | null): Promise<OrderDetail> {
  return apiRequest<OrderDetail>(`/orders/${orderId}/cancel`, {
    method: 'POST',
    body: JSON.stringify({ reason: reason || null }),
  });
}

export function confirmOrderReceipt(
  orderId: string,
  note?: string | null
): Promise<OrderDetail> {
  return apiRequest<OrderDetail>(`/orders/${orderId}/confirm-receipt`, {
    method: 'POST',
    body: JSON.stringify({ note: note || null }),
  });
}

export function getFarmerOrders(
  params: OrderQueryParams = {}
): Promise<PaginatedOrdersResponse> {
  return apiRequest<PaginatedOrdersResponse>(`/farmer/orders${buildOrderQuery(params)}`);
}

export function getFarmerOrderDetail(orderId: string): Promise<OrderDetail> {
  return apiRequest<OrderDetail>(`/farmer/orders/${orderId}`);
}

export function confirmOrderAsFarmer(
  orderId: string,
  note?: string | null
): Promise<OrderDetail> {
  return apiRequest<OrderDetail>(`/farmer/orders/${orderId}/confirm`, {
    method: 'POST',
    body: JSON.stringify({ note: note || null }),
  });
}

export function updateFarmerOrderStatus(
  orderId: string,
  status: FarmerNextOrderStatus,
  note?: string | null
): Promise<OrderDetail> {
  return apiRequest<OrderDetail>(`/farmer/orders/${orderId}/status`, {
    method: 'POST',
    body: JSON.stringify({ status, note: note || null }),
  });
}
