import { apiRequest } from './client';
import { OrderPaymentStatus } from './orders';

export type PaymentStatus =
  | 'created'
  | 'pending'
  | 'authorized'
  | 'captured'
  | 'failed'
  | 'cancelled'
  | 'refund_pending'
  | 'partially_refunded'
  | 'refunded';

export type RefundStatus = 'pending' | 'processed' | 'failed';

export interface PaymentGatewayConfig {
  provider: 'razorpay';
  mode: 'test' | 'live';
  currency: 'INR';
  configured: boolean;
  webhook_configured: boolean;
}

export interface InitiatePaymentResponse {
  payment_id: string;
  payment_reference: string;
  order_id: string;
  order_number: string;
  provider: 'razorpay';
  mode: 'test' | 'live';
  gateway_key_id: string;
  gateway_order_id: string;
  amount: string;
  amount_paise: number;
  currency: 'INR';
  status: PaymentStatus;
  buyer_name: string;
  description: string;
}

export interface VerifyPaymentPayload {
  razorpay_order_id: string;
  razorpay_payment_id: string;
  razorpay_signature: string;
}

export interface RecordPaymentFailurePayload {
  gateway_order_id: string;
  gateway_payment_id?: string | null;
  error_code?: string | null;
  error_description?: string | null;
}

export interface PaymentRefundItem {
  id: string;
  refund_reference: string;
  payment_id: string;
  order_id: string;
  provider: 'razorpay';
  gateway_refund_id: string | null;
  amount: string;
  amount_paise: number;
  currency: 'INR';
  status: RefundStatus;
  reason: string | null;
  failure_reason: string | null;
  processed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface PaymentSummary {
  id: string;
  payment_reference: string;
  order_id: string;
  order_number: string;
  crop_name: string;
  provider: 'razorpay';
  gateway_order_id: string | null;
  gateway_payment_id: string | null;
  amount: string;
  amount_paise: number;
  currency: 'INR';
  status: PaymentStatus;
  is_primary_capture: boolean;
  needs_reconciliation: boolean;
  reconciliation_reason: string | null;
  payment_method: string | null;
  gateway_signature_verified: boolean;
  failure_code: string | null;
  failure_reason: string | null;
  refunded_amount: string;
  pool_id?: string | null;
  is_group_order?: boolean;
  farmer_allocated_amount?: string | null;
  farmer_payout_status?: string | null;
  verified_at: string | null;
  captured_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface PaymentDetail extends PaymentSummary {
  gateway_summary: Record<string, unknown> | null;
  refunds: PaymentRefundItem[];
}

export interface PaginatedPaymentsResponse {
  items: PaymentSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export type SyncedOrderPaymentStatus = OrderPaymentStatus;

export async function getPaymentGatewayConfig(): Promise<PaymentGatewayConfig> {
  return apiRequest<PaymentGatewayConfig>('/payments/config');
}

export type TestPaymentMethod = 'upi' | 'card' | 'netbanking';

export interface TestCompletePaymentPayload {
  gateway_order_id: string;
  outcome: 'success' | 'failed';
  payment_method: TestPaymentMethod;
  failure_reason?: string;
}

export async function initiateOrderPayment(
  orderId: string,
  idempotencyKey?: string
): Promise<InitiatePaymentResponse> {
  return apiRequest<InitiatePaymentResponse>(`/payments/orders/${orderId}/initiate`, {
    method: 'POST',
    headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined,
    body: JSON.stringify(idempotencyKey ? { idempotency_key: idempotencyKey } : {}),
  });
}

export async function testInitiateOrderPayment(
  orderId: string,
  idempotencyKey?: string
): Promise<InitiatePaymentResponse> {
  return apiRequest<InitiatePaymentResponse>(`/payments/orders/${orderId}/test-initiate`, {
    method: 'POST',
    headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined,
    body: JSON.stringify(idempotencyKey ? { idempotency_key: idempotencyKey } : {}),
  });
}

export async function testCompleteOrderPayment(
  payload: TestCompletePaymentPayload
): Promise<PaymentDetail> {
  return apiRequest<PaymentDetail>('/payments/test-complete', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function verifyOrderPayment(
  payload: VerifyPaymentPayload
): Promise<PaymentDetail> {
  return apiRequest<PaymentDetail>('/payments/verify', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function recordPaymentFailure(
  payload: RecordPaymentFailurePayload
): Promise<PaymentDetail> {
  return apiRequest<PaymentDetail>('/payments/failure', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function getMyBuyerPayments(params: {
  order_id?: string;
  status?: string;
  page?: number;
  page_size?: number;
} = {}): Promise<PaginatedPaymentsResponse> {
  const qs = new URLSearchParams();
  if (params.order_id) qs.set('order_id', params.order_id);
  if (params.status) qs.set('status', params.status);
  if (params.page) qs.set('page', String(params.page));
  if (params.page_size) qs.set('page_size', String(params.page_size));
  const query = qs.toString();
  return apiRequest<PaginatedPaymentsResponse>(`/payments/my${query ? `?${query}` : ''}`);
}

export async function getPaymentDetail(paymentId: string): Promise<PaymentDetail> {
  return apiRequest<PaymentDetail>(`/payments/${paymentId}`);
}

export async function createPaymentRefund(
  paymentId: string,
  payload: { amount?: string; reason?: string | null; idempotency_key?: string } = {}
): Promise<PaymentRefundItem> {
  return apiRequest<PaymentRefundItem>(`/payments/${paymentId}/refunds`, {
    method: 'POST',
    headers: payload.idempotency_key
      ? { 'Idempotency-Key': payload.idempotency_key }
      : undefined,
    body: JSON.stringify(payload),
  });
}

export async function getPaymentRefunds(paymentId: string): Promise<PaymentRefundItem[]> {
  return apiRequest<PaymentRefundItem[]>(`/payments/${paymentId}/refunds`);
}

export async function getFarmerPayments(params: {
  order_id?: string;
  status?: string;
  page?: number;
  page_size?: number;
} = {}): Promise<PaginatedPaymentsResponse> {
  const qs = new URLSearchParams();
  if (params.order_id) qs.set('order_id', params.order_id);
  if (params.status) qs.set('status', params.status);
  if (params.page) qs.set('page', String(params.page));
  if (params.page_size) qs.set('page_size', String(params.page_size));
  const query = qs.toString();
  return apiRequest<PaginatedPaymentsResponse>(
    `/farmer/payments${query ? `?${query}` : ''}`
  );
}
