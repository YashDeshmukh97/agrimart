import { apiRequest } from './client';

export type DeliveryMethod = 'buyer_pickup' | 'transporter_delivery';

export type DeliveryStatus =
  | 'requested'
  | 'awaiting_transporter'
  | 'assigned'
  | 'pickup_scheduled'
  | 'ready_for_pickup'
  | 'picked_up'
  | 'in_transit'
  | 'delivery_attempted'
  | 'delivered'
  | 'completed'
  | 'cancelled'
  | 'failed';

export type TransporterVehicleType =
  | 'mini_truck'
  | 'pickup_van'
  | 'tractor_trolley'
  | 'heavy_truck'
  | 'tempo'
  | 'other';

export type TransporterAvailability = 'available' | 'busy' | 'offline';
export type TransporterAccountStatus =
  | 'pending_verification'
  | 'active'
  | 'inactive'
  | 'suspended';

export interface BuyerAddress {
  id: string;
  buyer_id: string;
  label: string;
  recipient_name: string;
  recipient_phone: string;
  address_line: string;
  locality: string | null;
  city: string;
  district: string;
  state: string;
  postal_code: string;
  delivery_instructions: string | null;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface BuyerAddressInput {
  label: string;
  recipient_name: string;
  recipient_phone: string;
  address_line: string;
  locality?: string | null;
  city: string;
  district: string;
  state: string;
  postal_code: string;
  delivery_instructions?: string | null;
  is_default?: boolean;
}

export interface PickupAddressSnapshot {
  contact_name: string;
  address_line: string;
  locality: string | null;
  district: string;
  state: string;
}

export interface DeliveryAddressSnapshot {
  label: string | null;
  recipient_name: string | null;
  recipient_phone: string | null;
  address_line: string;
  locality: string | null;
  city: string | null;
  district: string;
  state: string;
  postal_code: string | null;
}

export interface PublicTransporterSummary {
  user_id: string;
  display_name: string;
  transport_business_name: string;
  vehicle_type: TransporterVehicleType;
  vehicle_registration_ref: string;
  service_regions: string[];
  availability_status: TransporterAvailability;
  account_status: TransporterAccountStatus;
  phone_number: string | null;
}

export interface TransporterSummary {
  user_id: string;
  display_name: string;
  phone_number: string;
  email: string | null;
  transport_business_name: string;
  vehicle_type: TransporterVehicleType;
  vehicle_registration_ref: string;
  service_regions: string[];
  availability_status: TransporterAvailability;
  account_status: TransporterAccountStatus;
  state: string;
  district: string;
  is_active: boolean;
  verified_at: string | null;
  created_at: string;
}

export interface DeliveryHistoryEvent {
  id: string;
  delivery_id: string;
  actor_role: 'buyer' | 'farmer' | 'transporter' | 'admin';
  actor_name: string;
  is_self: boolean;
  previous_status: string | null;
  new_status: string;
  event_type: string;
  note: string | null;
  created_at: string;
}

export interface DeliveryProofItem {
  id: string;
  delivery_id: string;
  actor_role: 'buyer' | 'farmer' | 'transporter';
  uploaded_by_name: string;
  proof_type:
    | 'pickup_handover'
    | 'farmer_handover'
    | 'transporter_pickup'
    | 'delivery_proof'
    | 'buyer_receipt';
  reference_code: string;
  storage_reference: string | null;
  note: string | null;
  verification_status: 'recorded' | 'verified';
  created_at: string;
}

export interface DeliverySummary {
  id: string;
  delivery_reference: string;
  order_id: string;
  order_number: string;
  crop_name: string;
  quantity: string;
  unit: string;
  order_status: string;
  delivery_method: DeliveryMethod;
  status: DeliveryStatus;
  is_active_attempt: boolean;
  pickup_address_snapshot: PickupAddressSnapshot;
  delivery_address_snapshot: DeliveryAddressSnapshot | null;
  delivery_instructions: string | null;
  scheduled_pickup_at: string | null;
  scheduled_delivery_at: string | null;
  transporter_acknowledged_at: string | null;
  farmer_ready_at: string | null;
  pickup_confirmed_at: string | null;
  dispatched_at: string | null;
  last_attempt_at: string | null;
  delivered_at: string | null;
  completed_at: string | null;
  cancelled_at: string | null;
  failed_at: string | null;
  failure_reason: string | null;
  cancellation_reason: string | null;
  transporter: PublicTransporterSummary | null;
  created_at: string;
  updated_at: string;
}

export interface DeliveryDetail extends DeliverySummary {
  history: DeliveryHistoryEvent[];
  proofs: DeliveryProofItem[];
}

export interface PaginatedDeliveriesResponse {
  items: DeliverySummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface AdminLogisticsSummary {
  total_deliveries: number;
  pending_assignment: number;
  assigned_deliveries: number;
  in_transit_deliveries: number;
  completed_deliveries: number;
  failed_deliveries: number;
  active_transporters: number;
  pending_transporter_verification: number;
}

function buildDeliveryQuery(params: {
  status?: string;
  delivery_method?: string;
  search?: string;
  page?: number;
  page_size?: number;
}): string {
  const qs = new URLSearchParams();
  if (params.status) qs.set('status', params.status);
  if (params.delivery_method) qs.set('delivery_method', params.delivery_method);
  if (params.search) qs.set('search', params.search);
  if (params.page) qs.set('page', String(params.page));
  if (params.page_size) qs.set('page_size', String(params.page_size));
  const raw = qs.toString();
  return raw ? `?${raw}` : '';
}

export async function getBuyerAddresses(): Promise<BuyerAddress[]> {
  return apiRequest<BuyerAddress[]>('/buyer/addresses');
}

export async function createBuyerAddress(payload: BuyerAddressInput): Promise<BuyerAddress> {
  return apiRequest<BuyerAddress>('/buyer/addresses', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function createOrderDelivery(
  orderId: string,
  payload: {
    delivery_method: DeliveryMethod;
    address_id?: string | null;
    address?: (BuyerAddressInput & { save_to_address_book?: boolean }) | null;
    scheduled_pickup_at?: string | null;
    scheduled_delivery_at?: string | null;
    delivery_instructions?: string | null;
  }
): Promise<DeliveryDetail> {
  return apiRequest<DeliveryDetail>(`/orders/${orderId}/delivery`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function getMyBuyerDeliveries(
  params: { status?: string; delivery_method?: string; search?: string; page?: number; page_size?: number } = {}
): Promise<PaginatedDeliveriesResponse> {
  return apiRequest<PaginatedDeliveriesResponse>(`/deliveries/my${buildDeliveryQuery(params)}`);
}

export async function getDeliveryDetail(deliveryId: string): Promise<DeliveryDetail> {
  return apiRequest<DeliveryDetail>(`/deliveries/${deliveryId}`);
}

export async function rescheduleDelivery(
  deliveryId: string,
  payload: { scheduled_pickup_at: string; scheduled_delivery_at?: string | null; note?: string | null }
): Promise<DeliveryDetail> {
  return apiRequest<DeliveryDetail>(`/deliveries/${deliveryId}/schedule`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export async function confirmDeliveryReceipt(
  deliveryId: string,
  payload: { note?: string | null; reference_code?: string | null } = {}
): Promise<DeliveryDetail> {
  return apiRequest<DeliveryDetail>(`/deliveries/${deliveryId}/confirm-receipt`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function cancelDelivery(
  deliveryId: string,
  reason?: string | null
): Promise<DeliveryDetail> {
  return apiRequest<DeliveryDetail>(`/deliveries/${deliveryId}/cancel`, {
    method: 'POST',
    body: JSON.stringify({ reason: reason || null }),
  });
}

export async function getFarmerDeliveries(
  params: { status?: string; delivery_method?: string; search?: string; page?: number; page_size?: number } = {}
): Promise<PaginatedDeliveriesResponse> {
  return apiRequest<PaginatedDeliveriesResponse>(`/farmer/deliveries${buildDeliveryQuery(params)}`);
}

export async function getFarmerDeliveryDetail(deliveryId: string): Promise<DeliveryDetail> {
  return apiRequest<DeliveryDetail>(`/farmer/deliveries/${deliveryId}`);
}

export async function markDeliveryReady(
  deliveryId: string,
  payload: { note?: string | null } = {}
): Promise<DeliveryDetail> {
  return apiRequest<DeliveryDetail>(`/farmer/deliveries/${deliveryId}/ready`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function recordFarmerHandover(
  deliveryId: string,
  payload: { note?: string | null; reference_code?: string | null } = {}
): Promise<DeliveryDetail> {
  return apiRequest<DeliveryDetail>(`/farmer/deliveries/${deliveryId}/handover`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function getTransporterDeliveries(
  params: { status?: string; search?: string; page?: number; page_size?: number } = {}
): Promise<PaginatedDeliveriesResponse> {
  return apiRequest<PaginatedDeliveriesResponse>(
    `/transporter/deliveries${buildDeliveryQuery(params)}`
  );
}

export async function getTransporterDeliveryDetail(deliveryId: string): Promise<DeliveryDetail> {
  return apiRequest<DeliveryDetail>(`/transporter/deliveries/${deliveryId}`);
}

export async function updateTransporterAvailability(
  availability_status: TransporterAvailability
): Promise<TransporterSummary> {
  return apiRequest<TransporterSummary>('/transporter/availability', {
    method: 'PATCH',
    body: JSON.stringify({ availability_status }),
  });
}

export async function acknowledgeTransporterAssignment(
  deliveryId: string,
  note?: string | null
): Promise<DeliveryDetail> {
  return apiRequest<DeliveryDetail>(`/transporter/deliveries/${deliveryId}/acknowledge`, {
    method: 'POST',
    body: JSON.stringify({ note: note || null }),
  });
}

export async function confirmTransporterPickup(
  deliveryId: string,
  payload: { note?: string | null; reference_code?: string | null } = {}
): Promise<DeliveryDetail> {
  return apiRequest<DeliveryDetail>(`/transporter/deliveries/${deliveryId}/pickup`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function markTransporterInTransit(
  deliveryId: string,
  note?: string | null
): Promise<DeliveryDetail> {
  return apiRequest<DeliveryDetail>(`/transporter/deliveries/${deliveryId}/in-transit`, {
    method: 'POST',
    body: JSON.stringify({ note: note || null }),
  });
}

export async function recordTransporterAttempt(
  deliveryId: string,
  payload: { outcome: 'attempted_failed' | 'permanently_failed'; note: string }
): Promise<DeliveryDetail> {
  return apiRequest<DeliveryDetail>(`/transporter/deliveries/${deliveryId}/attempt`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function submitTransporterDeliveryProof(
  deliveryId: string,
  payload: { reference_code: string; storage_reference?: string | null; note?: string | null }
): Promise<DeliveryDetail> {
  return apiRequest<DeliveryDetail>(`/transporter/deliveries/${deliveryId}/proof`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function getAdminLogisticsSummary(): Promise<AdminLogisticsSummary> {
  return apiRequest<AdminLogisticsSummary>('/admin/logistics/summary');
}

export async function getAdminDeliveries(
  params: { status?: string; delivery_method?: string; search?: string; page?: number; page_size?: number } = {}
): Promise<PaginatedDeliveriesResponse> {
  return apiRequest<PaginatedDeliveriesResponse>(`/admin/deliveries${buildDeliveryQuery(params)}`);
}

export async function getAdminDeliveryDetail(deliveryId: string): Promise<DeliveryDetail> {
  return apiRequest<DeliveryDetail>(`/admin/deliveries/${deliveryId}`);
}

export async function assignTransporter(
  deliveryId: string,
  payload: {
    transporter_id: string;
    scheduled_pickup_at?: string | null;
    scheduled_delivery_at?: string | null;
    note?: string | null;
  }
): Promise<DeliveryDetail> {
  return apiRequest<DeliveryDetail>(`/admin/deliveries/${deliveryId}/assign`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function reassignTransporter(
  deliveryId: string,
  payload: {
    transporter_id: string;
    scheduled_pickup_at?: string | null;
    scheduled_delivery_at?: string | null;
    note?: string | null;
  }
): Promise<DeliveryDetail> {
  return apiRequest<DeliveryDetail>(`/admin/deliveries/${deliveryId}/reassign`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function getAdminTransporters(params: {
  account_status?: TransporterAccountStatus;
  region?: string;
} = {}): Promise<TransporterSummary[]> {
  const qs = new URLSearchParams();
  if (params.account_status) qs.set('account_status', params.account_status);
  if (params.region) qs.set('region', params.region);
  const raw = qs.toString();
  return apiRequest<TransporterSummary[]>(`/admin/transporters${raw ? `?${raw}` : ''}`);
}

export async function createTransporterAccount(payload: {
  full_name: string;
  phone: string;
  email?: string | null;
  password: string;
  state: string;
  district: string;
  transport_business_name: string;
  vehicle_type: TransporterVehicleType;
  vehicle_registration_ref: string;
  service_regions: string[];
  activate_immediately?: boolean;
}): Promise<TransporterSummary> {
  return apiRequest<TransporterSummary>('/admin/transporters', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateTransporterStatus(
  transporterId: string,
  payload: {
    account_status: TransporterAccountStatus;
    availability_status?: TransporterAvailability | null;
    note?: string | null;
  }
): Promise<TransporterSummary> {
  return apiRequest<TransporterSummary>(`/admin/transporters/${transporterId}/status`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}
