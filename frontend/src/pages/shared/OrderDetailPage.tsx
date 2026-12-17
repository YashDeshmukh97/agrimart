import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  Building2,
  CheckCircle2,
  Clock,
  Gavel,
  Loader2,
  MapPin,
  Package,
  RefreshCw,
  ShieldCheck,
  Truck,
  Users,
  XCircle,
} from 'lucide-react';
import { ApiError } from '../../api/client';
import {
  DeliverySummary,
  getFarmerDeliveries,
  getMyBuyerDeliveries,
} from '../../api/logistics';
import {
  cancelOrder,
  confirmOrderAsFarmer,
  confirmOrderReceipt,
  FarmerNextOrderStatus,
  getBuyerOrderDetail,
  getFarmerOrderDetail,
  OrderDetail,
  OrderStatus,
  updateFarmerOrderStatus,
} from '../../api/orders';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { OrderDeliveryPanel } from '../../components/logistics/OrderDeliveryPanel';
import { HarvestJourney } from '../../components/orders/HarvestJourney';
import { OrderDeliveryStepper } from '../../components/orders/OrderDeliveryStepper';
import { OrderPaymentPanel } from '../../components/payments/OrderPaymentPanel';
import { CropImage } from '../../components/ui/CropImage';
import { LiveSyncPill } from '../../components/ui/LiveSyncPill';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { Modal } from '../../components/ui/Modal';
import { PageHeader } from '../../components/ui/PageHeader';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { useLivePolling } from '../../hooks/useLivePolling';
import {
  getBuyerBidDetailPath,
  getFarmerBidDetailPath,
  ROUTES,
} from '../../routes/routeConfig';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

interface OrderDetailPageProps {
  role: 'farmer' | 'buyer';
}

type OrderModalAction =
  | { type: 'farmer_step'; nextStatus: FarmerNextOrderStatus; title: string }
  | { type: 'confirm_receipt'; title: string }
  | { type: 'cancel'; title: string }
  | null;

const CANCELLABLE_STATUSES: ReadonlySet<OrderStatus> = new Set([
  'placed',
  'confirmed',
  'processing',
]);

const POST_LOCK_ACTIVE_STATUSES: ReadonlySet<OrderStatus> = new Set([
  'ready_for_pickup',
  'dispatched',
  'delivered',
]);

export const OrderDetailPage: React.FC<OrderDetailPageProps> = ({ role }) => {
  const { orderId } = useParams<{ orderId: string }>();
  const { t, language } = useLanguage();
  const { showToast } = useToast();

  const [order, setOrder] = useState<OrderDetail | null>(null);
  const [linkedDelivery, setLinkedDelivery] = useState<DeliverySummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [modalAction, setModalAction] = useState<OrderModalAction>(null);
  const [actionNote, setActionNote] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const loadOrder = useCallback(async (silent = false) => {
    if (!orderId) return;
    if (!silent) {
      setLoading(true);
      setError(null);
    }
    try {
      const data =
        role === 'buyer'
          ? await getBuyerOrderDetail(orderId)
          : await getFarmerOrderDetail(orderId);
      setOrder(data);

      try {
        const delRes =
          role === 'buyer'
            ? await getMyBuyerDeliveries({ search: data.order_number, page_size: 20 })
            : await getFarmerDeliveries({ search: data.order_number, page_size: 20 });
        const matched =
          delRes.items.find((d) => d.order_id === data.id && d.is_active_attempt) ??
          delRes.items.find((d) => d.order_id === data.id) ??
          null;
        setLinkedDelivery(matched);
      } catch {
        setLinkedDelivery(null);
      }
    } catch (err) {
      if (!silent) {
        setError(err instanceof ApiError ? err.message : t.orders.loadError);
      }
    } finally {
      if (!silent) {
        setLoading(false);
      }
    }
  }, [orderId, role, t.orders.loadError]);

  const { lastUpdatedAt, isSyncing, markSynced } = useLivePolling(
    () => loadOrder(true),
    { intervalMs: 20000, enabled: !modalAction }
  );

  useEffect(() => {
    void loadOrder(false).then(() => markSynced());
  }, [loadOrder, markSynced]);

  const statusLabel = (status: string): string => {
    switch (status) {
      case 'placed':
        return t.orders.statusPlaced;
      case 'confirmed':
        return t.orders.statusConfirmed;
      case 'processing':
        return t.orders.statusProcessing;
      case 'ready_for_pickup':
        return t.orders.statusReadyForPickup;
      case 'dispatched':
        return t.orders.statusDispatched;
      case 'delivered':
        return t.orders.statusDelivered;
      case 'completed':
        return t.orders.statusCompleted;
      case 'cancelled':
        return t.orders.statusCancelled;
      default:
        return formatStatusLabel(status, language);
    }
  };

  const nextFarmerTransition = (
    status: OrderStatus
  ): { nextStatus: FarmerNextOrderStatus; label: string } | null => {
    switch (status) {
      case 'placed':
        return { nextStatus: 'confirmed', label: t.orders.confirmOrderBtn };
      case 'confirmed':
        return { nextStatus: 'processing', label: t.orders.markProcessingBtn };
      case 'processing':
        return { nextStatus: 'ready_for_pickup', label: t.orders.markReadyBtn };
      case 'ready_for_pickup':
        return { nextStatus: 'dispatched', label: t.orders.markDispatchedBtn };
      case 'dispatched':
        return { nextStatus: 'delivered', label: t.orders.markDeliveredBtn };
      default:
        return null;
    }
  };

  const handleConfirmModal = async () => {
    if (!order || !modalAction || submitting) return;
    setSubmitting(true);
    try {
      let updated: OrderDetail;
      const trimmedNote = actionNote.trim() || null;

      if (modalAction.type === 'farmer_step') {
        updated =
          modalAction.nextStatus === 'confirmed'
            ? await confirmOrderAsFarmer(order.id, trimmedNote)
            : await updateFarmerOrderStatus(order.id, modalAction.nextStatus, trimmedNote);
        showToast({
          type: 'success',
          title: t.orders.statusUpdated,
          description: `${updated.order_number} → ${statusLabel(updated.status)}`,
        });
      } else if (modalAction.type === 'confirm_receipt') {
        updated = await confirmOrderReceipt(order.id, trimmedNote);
        showToast({
          type: 'success',
          title: t.orders.receiptConfirmed,
          description: `${updated.order_number} → ${statusLabel(updated.status)}`,
        });
      } else {
        updated = await cancelOrder(order.id, trimmedNote);
        showToast({
          type: 'success',
          title: t.orders.orderCancelled,
          description: `${updated.order_number}`,
        });
      }

      setOrder(updated);
      setModalAction(null);
      setActionNote('');
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Action Failed',
        description: err instanceof ApiError ? err.message : 'Unable to update order.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const ordersListRoute = role === 'buyer' ? ROUTES.BUYER.ORDERS : ROUTES.FARMER.ORDERS;
  const farmerNext = order && role === 'farmer' ? nextFarmerTransition(order.status) : null;
  const canCancel = order !== null && CANCELLABLE_STATUSES.has(order.status);
  const canConfirmReceipt =
    order !== null && role === 'buyer' && order.status === 'delivered';

  return (
    <DashboardLayout role={role}>
      <PageHeader
        title={order ? `${order.order_number} — ${order.crop_name}` : t.orders.orderNumberLabel}
        subtitle={
          order
            ? `${statusLabel(order.status)} • ${formatINR(Number(order.total_amount), language)}`
            : ''
        }
        actions={
          <div className="flex flex-wrap gap-2">
            {order?.bid_id && !order.is_group_order && (
              <Link
                to={
                  role === 'buyer'
                    ? getBuyerBidDetailPath(order.bid_id)
                    : getFarmerBidDetailPath(order.bid_id)
                }
                className="mm-btn-secondary text-xs"
              >
                <Gavel className="h-4 w-4" />
                <span>{t.orders.viewBidBtn}</span>
              </Link>
            )}
            <Link to={ordersListRoute} className="mm-btn-secondary text-xs">
              <ArrowLeft className="h-4 w-4" />
              <span>{t.orders.backToOrders}</span>
            </Link>
          </div>
        }
      />

      {loading ? (
        <LoadingSpinner label={t.common.loadingData} />
      ) : error || !order ? (
        <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
          <AlertCircle className="h-8 w-8 text-red-600" />
          <p className="mt-3 text-sm font-bold text-slate-900">{error ?? t.orders.loadError}</p>
          <button type="button" onClick={() => void loadOrder()} className="mm-btn-primary mt-4">
            <RefreshCw className="h-4 w-4" />
            <span>{t.common.retry}</span>
          </button>
        </div>
      ) : (
        <div className="space-y-6">
          <HarvestJourney
            orderStatus={order.status}
            delivery={linkedDelivery}
            confirmedAt={order.confirmed_at}
            completedAt={order.completed_at}
            cancelledAt={order.cancelled_at}
            cancellationReason={order.cancellation_reason}
          />

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left Column: Snapshot, Actions, Timeline */}
          <div className="space-y-6 lg:col-span-7">
            {/* Status, Inventory & Fulfilment Actions Card */}
            <div className="mm-card p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <span
                    className={`inline-flex rounded-full border px-3 py-1 text-xs font-bold ${getStatusBadgeStyle(order.status)}`}
                  >
                    {statusLabel(order.status)}
                  </span>
                  {(order.inventory_restored || order.inventory_deducted) && (
                    <p
                      className={`mt-2 text-xs font-semibold ${
                        order.inventory_restored ? 'text-emerald-700' : 'text-slate-600'
                      }`}
                    >
                      {order.inventory_restored
                        ? t.orders.inventoryRestoredNote
                        : t.orders.inventoryDeductedNote}
                    </p>
                  )}
                </div>

                <div className="flex flex-wrap gap-2">
                  {farmerNext && (
                    <button
                      type="button"
                      onClick={() =>
                        setModalAction({
                          type: 'farmer_step',
                          nextStatus: farmerNext.nextStatus,
                          title: farmerNext.label,
                        })
                      }
                      className="mm-btn-primary text-xs"
                    >
                      <Truck className="h-4 w-4" />
                      <span>{farmerNext.label}</span>
                    </button>
                  )}

                  {canConfirmReceipt && (
                    <button
                      type="button"
                      onClick={() =>
                        setModalAction({
                          type: 'confirm_receipt',
                          title: t.orders.confirmReceiptTitle,
                        })
                      }
                      className="mm-btn-primary text-xs"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      <span>{t.orders.confirmReceiptBtn}</span>
                    </button>
                  )}

                  {canCancel && (
                    <button
                      type="button"
                      onClick={() =>
                        setModalAction({
                          type: 'cancel',
                          title: t.orders.confirmCancelTitle,
                        })
                      }
                      className="inline-flex min-h-[40px] items-center justify-center gap-1.5 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2 text-xs font-bold text-red-700 hover:bg-red-100"
                    >
                      <XCircle className="h-4 w-4" />
                      <span>{t.orders.cancelOrderBtn}</span>
                    </button>
                  )}
                </div>
              </div>

              {POST_LOCK_ACTIVE_STATUSES.has(order.status) && (
                <p className="mt-3 rounded-xl bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-800">
                  {t.orders.cancelLockedNote}
                </p>
              )}

              <div className="mt-4 border-t border-slate-100 pt-4">
                <div className="mb-2 flex justify-end">
                  <LiveSyncPill lastUpdatedAt={lastUpdatedAt} isSyncing={isSyncing} />
                </div>
                <OrderDeliveryStepper
                  orderStatus={order.status}
                  paymentStatus={order.payment_status}
                  deliveryStatus={linkedDelivery?.status ?? null}
                  hasTransporter={Boolean(linkedDelivery?.transporter)}
                  timestamps={{
                    acceptedAt: order.created_at,
                    paidAt: order.confirmed_at,
                    assignedAt: linkedDelivery?.scheduled_pickup_at ?? null,
                    pickedUpAt: order.status === 'dispatched' || order.status === 'delivered' || order.status === 'completed' ? order.updated_at : null,
                    deliveredAt: order.completed_at ?? null,
                  }}
                />
              </div>
            </div>

            {/* Locked Crop & Commercial Snapshot */}
            <div className="mm-card p-5">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-base font-bold text-forest-900">
                  {t.orders.cropSnapshotTitle}
                </h2>
                <span className="rounded-lg bg-forest-50 px-2.5 py-1 text-xs font-bold text-forest">
                  {order.order_number}
                </span>
              </div>

              <div className="mt-4 grid grid-cols-2 gap-3 rounded-xl bg-offwhite p-4 text-xs sm:grid-cols-3">
                <div>
                  <p className="text-slate-500">{t.orders.agreedPriceLabel}</p>
                  <p className="text-base font-extrabold text-forest">
                    {formatINR(Number(order.agreed_price_per_unit))}/{order.unit}
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">{t.orders.quantityLabel}</p>
                  <p className="text-base font-extrabold text-forest-900">
                    {Number(order.quantity)} {order.unit}
                  </p>
                </div>
                <div className="col-span-2 sm:col-span-1">
                  <p className="text-slate-500">{t.orders.totalAmountLabel}</p>
                  <p className="text-base font-extrabold text-forest-900">
                    {formatINR(Number(order.total_amount))}
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">{t.orders.categoryLabel}</p>
                  <p className="font-bold text-slate-800">{order.crop_category}</p>
                </div>
                <div>
                  <p className="text-slate-500">{t.orders.varietyLabel}</p>
                  <p className="font-bold text-slate-800">{order.crop_variety ?? '—'}</p>
                </div>
                <div>
                  <p className="text-slate-500">{t.orders.qualityLabel}</p>
                  <p className="font-bold text-slate-800">
                    {order.crop_quality_grade ? order.crop_quality_grade.toUpperCase() : '—'}
                  </p>
                </div>
              </div>
            </div>

            {order.is_group_order && (
              <div className="mm-card border-l-4 border-l-leaf p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Users className="h-5 w-5 text-forest" />
                    <h2 className="text-base font-bold text-forest-900">
                      Collective Pool Order{order.pool_title ? ` — ${order.pool_title}` : ''}
                    </h2>
                  </div>
                  {order.origin_districts && order.origin_districts.length > 0 && (
                    <span className="rounded-lg bg-forest-50 px-2.5 py-1 text-xs font-bold text-forest">
                      Origins: {order.origin_districts.join(' • ')}
                    </span>
                  )}
                </div>
                {order.multi_origin_notice && (
                  <p className="mt-2 rounded-xl bg-gold-50 px-3 py-2 text-xs font-semibold text-gold-900">
                    {order.multi_origin_notice}
                  </p>
                )}
                {order.my_allocation && (
                  <div className="mt-3 rounded-xl border border-forest-100 bg-offwhite p-3.5 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-extrabold text-forest-900">
                        Your Pro-Rata Share ({order.my_allocation.allocation_share_percentage}%)
                      </span>
                      <span
                        className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-bold ${getStatusBadgeStyle(
                          order.my_allocation.payout_status
                        )}`}
                      >
                        {formatStatusLabel(order.my_allocation.payout_status, language)}
                      </span>
                    </div>
                    <p className="mt-1 font-bold text-slate-700">
                      {order.my_allocation.allocated_quantity} {order.my_allocation.unit} →{' '}
                      <span className="text-forest">
                        {formatINR(Number(order.my_allocation.allocated_amount), language)}
                      </span>
                      {order.my_allocation.settlement_reference
                        ? ` • Settlement Ref: ${order.my_allocation.settlement_reference}`
                        : ''}
                    </p>
                    <p className="mt-1 text-[11px] text-slate-500">{t.pools.manualSettlementNotice}</p>
                  </div>
                )}
              </div>
            )}

            {/* Gateway Payment, Verification, Retry & Refund History */}
            <OrderPaymentPanel
              order={order}
              role={role}
              onOrderUpdated={loadOrder}
            />

            {/* Logistics & Delivery Management */}
            <OrderDeliveryPanel
              order={order}
              role={role}
              onOrderUpdated={loadOrder}
            />

            {/* Order Audit & Fulfilment Timeline */}
            <div className="mm-card p-5">
              <div className="flex items-center gap-2">
                <Clock className="h-4 w-4 text-forest" />
                <h2 className="text-base font-bold text-forest-900">{t.orders.timelineTitle}</h2>
              </div>

              {order.history.length === 0 ? (
                <p className="mt-3 text-xs text-slate-500">{t.orders.emptyTimeline}</p>
              ) : (
                <ol className="mt-4 space-y-3">
                  {order.history.map((event) => (
                    <li
                      key={event.id}
                      className="rounded-xl border border-slate-100 bg-offwhite/70 p-3.5 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-extrabold text-forest-900">
                          {event.previous_status
                            ? `${statusLabel(event.previous_status)} → ${statusLabel(event.new_status)}`
                            : statusLabel(event.new_status)}
                        </span>
                        <span className="text-[11px] font-semibold text-slate-500">
                          {new Date(event.created_at).toLocaleString('en-IN')}
                        </span>
                      </div>
                      <p className="mt-1 font-semibold uppercase tracking-wide text-[10px] text-forest">
                        {event.actor_role}
                      </p>
                      {event.note && <p className="mt-1.5 text-slate-700">{event.note}</p>}
                    </li>
                  ))}
                </ol>
              )}
            </div>
          </div>

          {/* Right Column: Crop Media, Delivery Details, Counterparty Public Card */}
          <div className="space-y-6 lg:col-span-5">
            <div className="mm-card overflow-hidden">
              <CropImage
                src={order.crop_image_urls[0]}
                alt={order.crop_name}
                category={order.crop_category ?? undefined}
                className="h-44 w-full"
              />
              <div className="p-5 space-y-3 text-xs">
                <div className="flex items-center gap-2 font-bold text-forest-900 text-sm">
                  <Package className="h-4 w-4 text-forest" />
                  <span>{t.orders.locationLabel}</span>
                </div>
                <div className="rounded-xl bg-offwhite p-3.5 space-y-2">
                  <div>
                    <p className="text-slate-500">{t.orders.deliveryAddressLabel}</p>
                    <p className="font-semibold text-slate-800">
                      {order.delivery_address ?? '—'}
                    </p>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <p className="text-slate-500">{t.orders.districtLabel}</p>
                      <p className="font-semibold text-slate-800">
                        {order.delivery_district ?? '—'}
                      </p>
                    </div>
                    <div>
                      <p className="text-slate-500">{t.orders.stateLabel}</p>
                      <p className="font-semibold text-slate-800">
                        {order.delivery_state ?? '—'}
                      </p>
                    </div>
                  </div>
                  <div>
                    <p className="text-slate-500">{t.orders.logisticsNotesLabel}</p>
                    <p className="font-semibold text-slate-800">
                      {order.logistics_notes ?? '—'}
                    </p>
                  </div>
                  {order.cancellation_reason && (
                    <div className="rounded-lg border border-red-200 bg-red-50 p-2.5 text-red-800">
                      <p className="font-bold">{t.orders.cancelReasonLabel}</p>
                      <p className="mt-0.5">{order.cancellation_reason}</p>
                    </div>
                  )}
                </div>
              </div>
            </div>

            {/* Public Counterparty Profile (Zero PII) */}
            <div className="mm-card p-5">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-bold text-forest-900">
                  {role === 'buyer' ? t.orders.farmerCardTitle : t.orders.buyerCardTitle}
                </h2>
                <span
                  className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(
                    role === 'buyer'
                      ? (order.farmer?.verification_status ?? 'pending')
                      : order.buyer.verification_status
                  )}`}
                >
                  <ShieldCheck className="h-3 w-3" />
                  <span>
                    {formatStatusLabel(
                      role === 'buyer'
                        ? (order.farmer?.verification_status ?? 'pending')
                        : order.buyer.verification_status
                    )}
                  </span>
                </span>
              </div>

              <div className="mt-3 space-y-2 text-xs text-slate-700">
                <p className="text-base font-extrabold text-forest-900">
                  {role === 'buyer'
                    ? (order.farmer?.display_name ?? 'Verified Farmer')
                    : order.buyer.display_name}
                </p>
                {role === 'farmer' && order.buyer.business_name && (
                  <p className="inline-flex items-center gap-1.5 font-semibold text-slate-700">
                    <Building2 className="h-3.5 w-3.5 text-forest" />
                    <span>{order.buyer.business_name}</span>
                  </p>
                )}
                <p className="flex items-center gap-1.5 text-slate-600">
                  <MapPin className="h-3.5 w-3.5 text-leaf-600" />
                  <span>
                    {[
                      role === 'buyer' ? order.farmer?.district : order.buyer.district,
                      role === 'buyer' ? order.farmer?.state : order.buyer.state,
                    ]
                      .filter(Boolean)
                      .join(', ') || 'India'}
                  </span>
                </p>
              </div>
            </div>
          </div>
        </div>
        </div>
      )}

      <Modal
        isOpen={Boolean(modalAction)}
        onClose={() => {
          if (!submitting) {
            setModalAction(null);
            setActionNote('');
          }
        }}
        title={modalAction?.title ?? ''}
        footer={
          <>
            <button
              type="button"
              disabled={submitting}
              onClick={() => {
                setModalAction(null);
                setActionNote('');
              }}
              className="mm-btn-secondary"
            >
              {t.orders.cancelAction}
            </button>
            <button
              type="button"
              disabled={submitting}
              onClick={() => void handleConfirmModal()}
              className="mm-btn-primary"
            >
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              <span>{t.orders.confirmAction}</span>
            </button>
          </>
        }
      >
        <div className="space-y-3 text-sm text-slate-700">
          {modalAction?.type === 'cancel' && <p>{t.orders.confirmCancelDesc}</p>}
          {modalAction?.type === 'confirm_receipt' && <p>{t.orders.confirmReceiptDesc}</p>}
          <div>
            <label htmlFor="order-action-note" className="mb-1 block text-xs font-semibold text-slate-600">
              {modalAction?.type === 'cancel'
                ? t.orders.cancelReasonLabel
                : t.orders.actionNoteLabel}
            </label>
            <input
              id="order-action-note"
              type="text"
              maxLength={500}
              value={actionNote}
              onChange={(e) => setActionNote(e.target.value)}
              placeholder={
                modalAction?.type === 'cancel'
                  ? t.orders.cancelReasonPlaceholder
                  : t.orders.actionNotePlaceholder
              }
              className="mm-input"
            />
          </div>
        </div>
      </Modal>
    </DashboardLayout>
  );
};
