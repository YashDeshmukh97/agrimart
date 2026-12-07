import { API_BASE_URL, ApiError, apiRequest, getStoredAccessToken } from './client';

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export type UserRoleType = 'farmer' | 'buyer' | 'transporter' | 'admin';
export type UserStatusAction = 'activate' | 'deactivate' | 'suspend' | 'reactivate';
export type FarmerEffectiveStatus = 'pending' | 'verified' | 'rejected' | 'suspended';
export type CropModerationAction = 'flag' | 'under_review' | 'clear' | 'archive' | 'restore';
export type CropModerationStatus = 'clear' | 'flagged' | 'under_review' | 'archived_by_admin';
export type AdminReportType =
  | 'users'
  | 'farmers'
  | 'crops'
  | 'orders'
  | 'bids'
  | 'payments'
  | 'refunds'
  | 'deliveries'
  | 'transporters';

export interface AdminDashboardKPIs {
  total_users: number;
  active_farmers: number;
  active_buyers: number;
  active_transporters: number;
  pending_transporter_verification: number;
  pending_farmer_verification: number;
  total_crop_listings: number;
  active_crop_listings: number;
  pending_moderation_cases: number;
  total_orders: number;
  orders_awaiting_fulfilment: number;
  completed_orders: number;
  cancelled_orders: number;
  total_bids: number;
  accepted_bids: number;
  total_deliveries: number;
  deliveries_in_transit: number;
  completed_deliveries: number;
  failed_deliveries: number;
  total_payments: number;
  captured_payments: number;
  pending_refunds: number;
  reconciliation_required_payments: number;
  total_order_value: string | number;
  completed_order_value: string | number;
  captured_payment_value: string | number;
  refunded_value: string | number;
}

export interface DateCountValuePoint {
  date: string;
  count: number;
  value?: string | number | null;
}

export interface FarmerBuyerGrowthPoint {
  date: string;
  farmers: number;
  buyers: number;
  transporters: number;
}

export interface LabelCountPoint {
  label: string;
  count: number;
  value?: string | number | null;
}

export interface OrderOutcomePoint {
  date: string;
  completed: number;
  cancelled: number;
  active: number;
}

export interface AdminAnalyticsData {
  user_registration_trend: DateCountValuePoint[];
  farmer_buyer_growth: FarmerBuyerGrowthPoint[];
  crop_category_distribution: LabelCountPoint[];
  crop_status_distribution: LabelCountPoint[];
  orders_over_time: DateCountValuePoint[];
  order_completion_vs_cancellation: OrderOutcomePoint[];
  bid_acceptance_trend: DateCountValuePoint[];
  delivery_status_distribution: LabelCountPoint[];
  payment_status_distribution: LabelCountPoint[];
  financial_summary: {
    transaction_count: number;
    total_order_value: string | number;
    captured_payment_value: string | number;
    refunded_value: string | number;
    disclaimer: string;
  };
}

export interface AdminUserSummary {
  id: string;
  full_name: string;
  phone: string;
  email: string | null;
  role: UserRoleType;
  state: string;
  district: string;
  village_or_city: string | null;
  verification_status: 'pending' | 'verified' | 'rejected';
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface AdminAuditLogItem {
  id: string;
  admin_id: string;
  admin_name: string;
  action: string;
  target_type: string;
  target_id: string;
  request_id: string | null;
  outcome: 'success' | 'failure';
  details: Record<string, unknown>;
  created_at: string;
}

export interface AdminUserDetail {
  user: AdminUserSummary;
  farmer_profile: Record<string, unknown> | null;
  buyer_profile: Record<string, unknown> | null;
  transporter_profile: Record<string, unknown> | null;
  activity: {
    listings_count: number;
    bids_count: number;
    orders_as_buyer_count: number;
    orders_as_farmer_count: number;
    deliveries_count: number;
    payments_count: number;
    active_refresh_sessions: number;
  };
  recent_listings: Array<{
    id: string;
    crop_name: string;
    category: string;
    quantity: string | number;
    unit: string;
    status: string;
    moderation_status: string;
    created_at: string;
  }>;
  recent_orders: Array<{
    id: string;
    order_number: string;
    crop_name: string;
    total_amount: string | number;
    status: string;
    payment_status: string;
    created_at: string;
  }>;
  recent_audit_logs: AdminAuditLogItem[];
}

export interface AdminFarmerSummary {
  user_id: string;
  full_name: string;
  phone: string;
  email: string | null;
  state: string;
  district: string;
  village_or_city: string | null;
  farm_size_acres: string | number | null;
  fpo_name: string | null;
  primary_crops: string[];
  verification_status: 'pending' | 'verified' | 'rejected';
  is_active: boolean;
  effective_status: FarmerEffectiveStatus;
  crop_listing_count: number;
  order_count: number;
  created_at: string;
}

export interface AdminBuyerSummary {
  user_id: string;
  full_name: string;
  phone: string;
  email: string | null;
  state: string;
  district: string;
  business_name: string | null;
  business_type: string | null;
  gst_number: string | null;
  mandi_license_no: string | null;
  preferred_categories: string[];
  verification_status: 'pending' | 'verified' | 'rejected';
  is_active: boolean;
  bids_count: number;
  orders_placed_count: number;
  completed_orders_count: number;
  cancelled_orders_count: number;
  created_at: string;
}

export interface AdminBuyerDetail {
  buyer: AdminBuyerSummary;
  recent_bids: Array<{
    id: string;
    crop_name: string | null;
    offered_price_per_unit: string | number;
    quantity_requested: string | number;
    total_amount: string | number;
    status: string;
    created_at: string;
  }>;
  recent_orders: Array<{
    id: string;
    order_number: string;
    crop_name: string;
    total_amount: string | number;
    status: string;
    payment_status: string;
    created_at: string;
  }>;
}

export interface AdminCropSummary {
  id: string;
  farmer_id: string;
  farmer_name: string;
  farmer_district: string;
  farmer_state: string;
  crop_name: string;
  category: string;
  variety: string | null;
  quantity: string | number;
  initial_quantity: string | number;
  unit: string;
  min_price_per_unit: string | number;
  quality_grade: string;
  status: string;
  archive_reason: string | null;
  archived_at: string | null;
  moderation_status: CropModerationStatus;
  moderation_note: string | null;
  moderated_at: string | null;
  moderated_by_id: string | null;
  created_at: string;
}

export interface AdminCropDetail {
  crop: AdminCropSummary;
  farmer_verification_status: string;
  farmer_is_active: boolean;
  has_historical_relations: boolean;
  bids_count: number;
  orders_count: number;
  moderation_history: AdminAuditLogItem[];
}

export interface AdminOrderSummary {
  id: string;
  order_number: string;
  buyer_id: string;
  buyer_name: string;
  farmer_id: string | null;
  farmer_name: string | null;
  crop_name: string;
  crop_category: string | null;
  quantity: string | number;
  unit: string;
  agreed_price_per_unit: string | number;
  total_amount: string | number;
  status: string;
  payment_status: string;
  delivery_method: string | null;
  delivery_status: string | null;
  delivery_reference: string | null;
  created_at: string;
}

export interface AdminOrderDetail {
  order: AdminOrderSummary;
  delivery_address: string;
  delivery_district: string;
  delivery_state: string;
  logistics_notes: string | null;
  inventory_deducted: boolean;
  inventory_restored: boolean;
  cancellation_reason: string | null;
  confirmed_at: string | null;
  completed_at: string | null;
  cancelled_at: string | null;
  history: Array<{
    id: string;
    actor_role: string;
    actor_name: string;
    previous_status: string | null;
    new_status: string;
    action: string;
    note: string | null;
    created_at: string;
  }>;
}

export interface AdminBidSummary {
  id: string;
  target_type: 'listing' | 'pool';
  listing_id: string | null;
  pool_id: string | null;
  crop_name: string;
  buyer_id: string;
  buyer_name: string;
  farmer_id: string | null;
  farmer_name: string | null;
  offered_price_per_unit: string | number;
  quantity_requested: string | number;
  total_amount: string | number;
  status: string;
  last_actor_role: string;
  created_at: string;
}

export interface AdminBidDetail {
  bid: AdminBidSummary;
  message: string | null;
  expires_at: string | null;
  order_id: string | null;
  order_number: string | null;
  negotiations: Array<{
    id: string;
    sender_role: string;
    sender_name: string;
    action: string;
    proposed_price_per_unit: string | number;
    proposed_quantity: string | number;
    note: string | null;
    created_at: string;
  }>;
}

export interface AdminPaymentSummary {
  id: string;
  payment_reference: string;
  order_id: string;
  order_number: string;
  order_status: string;
  buyer_id: string;
  buyer_name: string;
  provider: string;
  amount: string | number;
  amount_paise: number;
  currency: string;
  status: string;
  payment_method: string | null;
  is_primary_capture: boolean;
  needs_reconciliation: boolean;
  reconciliation_reason: string | null;
  refunded_amount: string | number;
  refund_status_summary: string;
  gateway_signature_verified: boolean;
  captured_at: string | null;
  created_at: string;
}

export interface AdminPaymentDetail {
  payment: AdminPaymentSummary;
  gateway_order_id: string | null;
  gateway_payment_id: string | null;
  failure_code: string | null;
  failure_reason: string | null;
  verified_at: string | null;
  refunds: Array<{
    id: string;
    refund_reference: string;
    amount: string | number;
    status: string;
    reason: string | null;
    failure_reason: string | null;
    processed_at: string | null;
    created_at: string;
  }>;
  webhook_events: Array<{
    id: string;
    event_id: string;
    event_type: string;
    processing_status: string;
    signature_verified: boolean;
    outcome_note: string | null;
    processed_at: string | null;
    created_at: string;
  }>;
}

export interface AdminReportResult {
  report_type: AdminReportType;
  columns: string[];
  rows: Array<Record<string, unknown>>;
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  generated_at: string;
}

function buildQs(params: Record<string, string | number | boolean | undefined>): string {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== '' && v !== 'all') {
      qs.set(k, String(v));
    }
  });
  const str = qs.toString();
  return str ? `?${str}` : '';
}

export function getAdminDashboard(): Promise<AdminDashboardKPIs> {
  return apiRequest<AdminDashboardKPIs>('/admin/dashboard');
}

export function getAdminAnalytics(days = 30): Promise<AdminAnalyticsData> {
  return apiRequest<AdminAnalyticsData>(`/admin/analytics?days=${days}`);
}

export function getAdminUsers(params: {
  search?: string;
  role?: string;
  is_active?: string;
  from_date?: string;
  to_date?: string;
  page?: number;
  page_size?: number;
}): Promise<PaginatedResponse<AdminUserSummary>> {
  const qs = buildQs({
    search: params.search,
    role: params.role,
    is_active: params.is_active === 'all' ? undefined : params.is_active,
    from_date: params.from_date,
    to_date: params.to_date,
    page: params.page ?? 1,
    page_size: params.page_size ?? 15,
  });
  return apiRequest<PaginatedResponse<AdminUserSummary>>(`/admin/users${qs}`);
}

export function getAdminUserDetail(userId: string): Promise<AdminUserDetail> {
  return apiRequest<AdminUserDetail>(`/admin/users/${userId}`);
}

export function updateAdminUserStatus(
  userId: string,
  payload: { action: UserStatusAction; reason: string }
): Promise<AdminUserSummary> {
  return apiRequest<AdminUserSummary>(`/admin/users/${userId}/status`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function getAdminFarmers(params: {
  search?: string;
  status?: string;
  page?: number;
  page_size?: number;
}): Promise<PaginatedResponse<AdminFarmerSummary>> {
  const qs = buildQs(params);
  return apiRequest<PaginatedResponse<AdminFarmerSummary>>(`/admin/farmers${qs}`);
}

export function verifyAdminFarmer(farmerId: string, reason?: string): Promise<AdminFarmerSummary> {
  return apiRequest<AdminFarmerSummary>(`/admin/farmers/${farmerId}/verify`, {
    method: 'POST',
    body: JSON.stringify(reason ? { reason } : {}),
  });
}

export function rejectAdminFarmer(farmerId: string, reason: string): Promise<AdminFarmerSummary> {
  return apiRequest<AdminFarmerSummary>(`/admin/farmers/${farmerId}/reject`, {
    method: 'POST',
    body: JSON.stringify({ reason }),
  });
}

export function suspendAdminFarmer(farmerId: string, reason: string): Promise<AdminFarmerSummary> {
  return apiRequest<AdminFarmerSummary>(`/admin/farmers/${farmerId}/suspend`, {
    method: 'POST',
    body: JSON.stringify({ reason }),
  });
}

export function reactivateAdminFarmer(
  farmerId: string,
  reason?: string
): Promise<AdminFarmerSummary> {
  return apiRequest<AdminFarmerSummary>(`/admin/farmers/${farmerId}/reactivate`, {
    method: 'POST',
    body: JSON.stringify(reason ? { reason } : {}),
  });
}

export function getAdminBuyers(params: {
  search?: string;
  is_active?: string;
  page?: number;
  page_size?: number;
}): Promise<PaginatedResponse<AdminBuyerSummary>> {
  const qs = buildQs({
    search: params.search,
    is_active: params.is_active === 'all' ? undefined : params.is_active,
    page: params.page ?? 1,
    page_size: params.page_size ?? 15,
  });
  return apiRequest<PaginatedResponse<AdminBuyerSummary>>(`/admin/buyers${qs}`);
}

export function getAdminBuyerDetail(buyerId: string): Promise<AdminBuyerDetail> {
  return apiRequest<AdminBuyerDetail>(`/admin/buyers/${buyerId}`);
}

export function getAdminCrops(params: {
  search?: string;
  category?: string;
  location?: string;
  status?: string;
  moderation_status?: string;
  from_date?: string;
  to_date?: string;
  page?: number;
  page_size?: number;
}): Promise<PaginatedResponse<AdminCropSummary>> {
  const qs = buildQs(params);
  return apiRequest<PaginatedResponse<AdminCropSummary>>(`/admin/crops${qs}`);
}

export function getAdminCropDetail(cropId: string): Promise<AdminCropDetail> {
  return apiRequest<AdminCropDetail>(`/admin/crops/${cropId}`);
}

export function moderateAdminCrop(
  cropId: string,
  payload: { action: CropModerationAction; reason: string }
): Promise<AdminCropDetail> {
  return apiRequest<AdminCropDetail>(`/admin/crops/${cropId}/moderate`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function getAdminOrders(params: {
  search?: string;
  status?: string;
  payment_status?: string;
  delivery_method?: string;
  delivery_status?: string;
  from_date?: string;
  to_date?: string;
  page?: number;
  page_size?: number;
}): Promise<PaginatedResponse<AdminOrderSummary>> {
  const qs = buildQs(params);
  return apiRequest<PaginatedResponse<AdminOrderSummary>>(`/admin/orders${qs}`);
}

export function getAdminOrderDetail(orderId: string): Promise<AdminOrderDetail> {
  return apiRequest<AdminOrderDetail>(`/admin/orders/${orderId}`);
}

export function getAdminBids(params: {
  search?: string;
  status?: string;
  page?: number;
  page_size?: number;
}): Promise<PaginatedResponse<AdminBidSummary>> {
  const qs = buildQs(params);
  return apiRequest<PaginatedResponse<AdminBidSummary>>(`/admin/bids${qs}`);
}

export function getAdminBidDetail(bidId: string): Promise<AdminBidDetail> {
  return apiRequest<AdminBidDetail>(`/admin/bids/${bidId}`);
}

export function getAdminPayments(params: {
  search?: string;
  status?: string;
  refund_status?: string;
  reconciliation_only?: boolean;
  page?: number;
  page_size?: number;
}): Promise<PaginatedResponse<AdminPaymentSummary>> {
  const qs = buildQs({
    search: params.search,
    status: params.status,
    refund_status: params.refund_status,
    reconciliation_only: params.reconciliation_only ? 'true' : undefined,
    page: params.page ?? 1,
    page_size: params.page_size ?? 15,
  });
  return apiRequest<PaginatedResponse<AdminPaymentSummary>>(`/admin/payments${qs}`);
}

export function getAdminPaymentDetail(paymentId: string): Promise<AdminPaymentDetail> {
  return apiRequest<AdminPaymentDetail>(`/admin/payments/${paymentId}`);
}

export function initiateAdminPaymentRefund(
  paymentId: string,
  payload: { amount?: number; reason: string }
): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>(`/admin/payments/${paymentId}/refund`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function getAdminAuditLogs(params: {
  search?: string;
  action?: string;
  target_type?: string;
  outcome?: string;
  from_date?: string;
  to_date?: string;
  page?: number;
  page_size?: number;
}): Promise<PaginatedResponse<AdminAuditLogItem>> {
  const qs = buildQs(params);
  return apiRequest<PaginatedResponse<AdminAuditLogItem>>(`/admin/audit-logs${qs}`);
}

export function getAdminReport(
  reportType: AdminReportType,
  params: {
    from_date?: string;
    to_date?: string;
    role?: string;
    status?: string;
    page?: number;
    page_size?: number;
  }
): Promise<AdminReportResult> {
  const qs = buildQs(params);
  return apiRequest<AdminReportResult>(`/admin/reports/${reportType}${qs}`);
}

export async function downloadAdminReportCsv(
  reportType: AdminReportType,
  params: {
    from_date?: string;
    to_date?: string;
    role?: string;
    status?: string;
  }
): Promise<void> {
  const qs = buildQs(params);
  const token = getStoredAccessToken();
  const res = await fetch(`${API_BASE_URL}/admin/reports/${reportType}/export${qs}`, {
    method: 'GET',
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    throw new ApiError(`CSV export failed (${res.status})`, res.status, `HTTP_${res.status}`);
  }
  const blob = await res.blob();
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `mandimitra-${reportType}-report.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}
