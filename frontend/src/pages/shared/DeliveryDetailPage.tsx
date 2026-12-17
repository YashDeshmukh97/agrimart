import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  Calendar,
  CheckCircle2,
  Clock,
  FileCheck2,
  Loader2,
  MapPin,
  RefreshCw,
  ShoppingBag,
  Truck,
  XCircle,
} from 'lucide-react';
import { ApiError } from '../../api/client';
import {
  acknowledgeTransporterAssignment,
  assignTransporter,
  cancelDelivery,
  confirmDeliveryReceipt,
  confirmTransporterPickup,
  DeliveryDetail,
  getAdminDeliveryDetail,
  getAdminTransporters,
  getDeliveryDetail,
  getFarmerDeliveryDetail,
  getTransporterDeliveryDetail,
  markDeliveryReady,
  markTransporterInTransit,
  reassignTransporter,
  recordFarmerHandover,
  recordTransporterAttempt,
  rescheduleDelivery,
  submitTransporterDeliveryProof,
  TransporterSummary,
} from '../../api/logistics';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { OrderDeliveryStepper } from '../../components/orders/OrderDeliveryStepper';
import { LiveSyncPill } from '../../components/ui/LiveSyncPill';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { Modal } from '../../components/ui/Modal';
import { PageHeader } from '../../components/ui/PageHeader';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { useLivePolling } from '../../hooks/useLivePolling';
import {
  getBuyerOrderDetailPath,
  getFarmerOrderDetailPath,
  ROUTES,
} from '../../routes/routeConfig';
import { formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

interface DeliveryDetailPageProps {
  role: 'buyer' | 'farmer' | 'transporter' | 'admin';
}

type ActionModalKind =
  | 'confirm_receipt'
  | 'cancel'
  | 'farmer_ready'
  | 'farmer_handover'
  | 'transporter_ack'
  | 'transporter_pickup'
  | 'transporter_transit'
  | 'transporter_attempt'
  | 'transporter_proof'
  | 'reschedule'
  | 'admin_assign'
  | 'admin_reassign'
  | null;

export const DeliveryDetailPage: React.FC<DeliveryDetailPageProps> = ({ role }) => {
  const { deliveryId } = useParams<{ deliveryId: string }>();
  const { t, language } = useLanguage();
  const { showToast } = useToast();

  const [delivery, setDelivery] = useState<DeliveryDetail | null>(null);
  const [transporters, setTransporters] = useState<TransporterSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [modalKind, setModalKind] = useState<ActionModalKind>(null);
  const [noteInput, setNoteInput] = useState('');
  const [refCodeInput, setRefCodeInput] = useState('');
  const [storageRefInput, setStorageRefInput] = useState('');
  const [attemptOutcome, setAttemptOutcome] = useState<'attempted_failed' | 'permanently_failed'>(
    'attempted_failed'
  );
  const [pickupDateInput, setPickupDateInput] = useState('');
  const [deliveryDateInput, setDeliveryDateInput] = useState('');
  const [selectedTransporterId, setSelectedTransporterId] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const loadDetail = useCallback(async (silent = false) => {
    if (!deliveryId) return;
    if (!silent) {
      setLoading(true);
      setError(null);
    }
    try {
      const data =
        role === 'buyer'
          ? await getDeliveryDetail(deliveryId)
          : role === 'farmer'
            ? await getFarmerDeliveryDetail(deliveryId)
            : role === 'transporter'
              ? await getTransporterDeliveryDetail(deliveryId)
              : await getAdminDeliveryDetail(deliveryId);
      setDelivery(data);

      if (role === 'admin') {
        const tpList = await getAdminTransporters({ account_status: 'active' }).catch(
          () => [] as TransporterSummary[]
        );
        setTransporters(tpList);
        if (tpList.length > 0) {
          setSelectedTransporterId((prev) => prev || tpList[0].user_id);
        }
      }
    } catch (err) {
      if (!silent) {
        setError(err instanceof ApiError ? err.message : 'Unable to load delivery.');
      }
    } finally {
      if (!silent) {
        setLoading(false);
      }
    }
  }, [deliveryId, role]);

  const { lastUpdatedAt, isSyncing, markSynced } = useLivePolling(
    () => loadDetail(true),
    { intervalMs: 20000, enabled: !modalKind }
  );

  useEffect(() => {
    void loadDetail(false).then(() => markSynced());
  }, [loadDetail, markSynced]);

  const closeModal = () => {
    if (submitting) return;
    setModalKind(null);
    setNoteInput('');
    setRefCodeInput('');
    setStorageRefInput('');
  };

  const handleModalSubmit = async () => {
    if (!delivery || !modalKind || submitting) return;
    setSubmitting(true);
    try {
      let updated: DeliveryDetail;
      const note = noteInput.trim() || null;

      switch (modalKind) {
        case 'confirm_receipt':
          updated = await confirmDeliveryReceipt(delivery.id, {
            note,
            reference_code: refCodeInput.trim() || null,
          });
          break;
        case 'cancel':
          updated = await cancelDelivery(delivery.id, note);
          break;
        case 'farmer_ready':
          updated = await markDeliveryReady(delivery.id, { note });
          break;
        case 'farmer_handover':
          updated = await recordFarmerHandover(delivery.id, {
            note,
            reference_code: refCodeInput.trim() || null,
          });
          break;
        case 'transporter_ack':
          updated = await acknowledgeTransporterAssignment(delivery.id, note);
          break;
        case 'transporter_pickup':
          updated = await confirmTransporterPickup(delivery.id, {
            note,
            reference_code: refCodeInput.trim() || null,
          });
          break;
        case 'transporter_transit':
          updated = await markTransporterInTransit(delivery.id, note);
          break;
        case 'transporter_attempt':
          updated = await recordTransporterAttempt(delivery.id, {
            outcome: attemptOutcome,
            note: noteInput.trim() || 'Delivery attempt logged.',
          });
          break;
        case 'transporter_proof':
          updated = await submitTransporterDeliveryProof(delivery.id, {
            reference_code: refCodeInput.trim(),
            storage_reference: storageRefInput.trim() || null,
            note,
          });
          break;
        case 'reschedule':
          updated = await rescheduleDelivery(delivery.id, {
            scheduled_pickup_at: new Date(pickupDateInput).toISOString(),
            scheduled_delivery_at: deliveryDateInput
              ? new Date(deliveryDateInput).toISOString()
              : null,
            note,
          });
          break;
        case 'admin_assign':
          updated = await assignTransporter(delivery.id, {
            transporter_id: selectedTransporterId,
            scheduled_pickup_at: pickupDateInput
              ? new Date(pickupDateInput).toISOString()
              : null,
            scheduled_delivery_at: deliveryDateInput
              ? new Date(deliveryDateInput).toISOString()
              : null,
            note,
          });
          break;
        case 'admin_reassign':
          updated = await reassignTransporter(delivery.id, {
            transporter_id: selectedTransporterId,
            scheduled_pickup_at: pickupDateInput
              ? new Date(pickupDateInput).toISOString()
              : null,
            scheduled_delivery_at: deliveryDateInput
              ? new Date(deliveryDateInput).toISOString()
              : null,
            note,
          });
          break;
      }

      setDelivery(updated);
      closeModal();
      showToast({
        type: 'success',
        title: 'Delivery Updated',
        description: `${updated.delivery_reference} → ${formatStatusLabel(updated.status, language)}`,
      });
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Action Failed',
        description: err instanceof ApiError ? err.message : 'Unable to update delivery.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const backRoute =
    role === 'buyer'
      ? ROUTES.BUYER.DELIVERIES
      : role === 'farmer'
        ? ROUTES.FARMER.DELIVERIES
        : role === 'transporter'
          ? ROUTES.TRANSPORTER.DELIVERIES
          : ROUTES.ADMIN.LOGISTICS;

  const canCancel =
    delivery !== null &&
    (role === 'buyer' || role === 'admin') &&
    ['requested', 'awaiting_transporter', 'assigned', 'pickup_scheduled', 'ready_for_pickup'].includes(
      delivery.status
    );

  const canBuyerConfirmReceipt =
    delivery !== null &&
    role === 'buyer' &&
    ((delivery.delivery_method === 'buyer_pickup' && delivery.status === 'picked_up') ||
      (delivery.delivery_method === 'transporter_delivery' && delivery.status === 'delivered'));

  const canFarmerReady =
    delivery !== null &&
    role === 'farmer' &&
    ((delivery.delivery_method === 'buyer_pickup' && delivery.status === 'requested') ||
      (delivery.delivery_method === 'transporter_delivery' &&
        ['assigned', 'pickup_scheduled', 'awaiting_transporter'].includes(delivery.status)));

  const canFarmerHandover =
    delivery !== null && role === 'farmer' && delivery.status === 'ready_for_pickup';

  const canTransporterAck =
    delivery !== null &&
    role === 'transporter' &&
    ['assigned', 'pickup_scheduled', 'ready_for_pickup'].includes(delivery.status) &&
    !delivery.transporter_acknowledged_at;

  const canTransporterPickup =
    delivery !== null &&
    role === 'transporter' &&
    delivery.status === 'ready_for_pickup';

  const canTransporterTransit =
    delivery !== null &&
    role === 'transporter' &&
    ['picked_up', 'delivery_attempted'].includes(delivery.status);

  const canTransporterAttemptOrProof =
    delivery !== null &&
    role === 'transporter' &&
    ['in_transit', 'delivery_attempted'].includes(delivery.status);

  const canAdminAssign =
    delivery !== null &&
    role === 'admin' &&
    delivery.delivery_method === 'transporter_delivery' &&
    !delivery.transporter &&
    ['awaiting_transporter', 'requested'].includes(delivery.status);

  const canAdminReassign =
    delivery !== null &&
    role === 'admin' &&
    delivery.delivery_method === 'transporter_delivery' &&
    Boolean(delivery.transporter) &&
    ['assigned', 'pickup_scheduled', 'ready_for_pickup'].includes(delivery.status);

  const canReschedule =
    delivery !== null &&
    ['requested', 'awaiting_transporter', 'assigned', 'pickup_scheduled', 'ready_for_pickup'].includes(
      delivery.status
    );

  return (
    <DashboardLayout role={role}>
      <PageHeader
        title={delivery ? `${delivery.delivery_reference} — ${delivery.crop_name}` : t.logistics.deliveryRefLabel}
        subtitle={
          delivery
            ? `${delivery.order_number} • ${Number(delivery.quantity)} ${delivery.unit} • ${formatStatusLabel(delivery.status, language)}`
            : ''
        }
        actions={
          <div className="flex flex-wrap gap-2">
            {delivery && (role === 'buyer' || role === 'farmer') && (
              <Link
                to={
                  role === 'buyer'
                    ? getBuyerOrderDetailPath(delivery.order_id)
                    : getFarmerOrderDetailPath(delivery.order_id)
                }
                className="mm-btn-secondary text-xs"
              >
                <ShoppingBag className="h-4 w-4" />
                <span>{delivery.order_number}</span>
              </Link>
            )}
            <Link to={backRoute} className="mm-btn-secondary text-xs">
              <ArrowLeft className="h-4 w-4" />
              <span>{t.common.back}</span>
            </Link>
          </div>
        }
      />

      {loading ? (
        <LoadingSpinner label={t.common.loadingData} />
      ) : error || !delivery ? (
        <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
          <AlertCircle className="h-8 w-8 text-red-600" />
          <p className="mt-3 text-sm font-bold text-slate-900">{error ?? t.common.deliveryNotFound}</p>
          <button type="button" onClick={() => void loadDetail()} className="mm-btn-primary mt-4">
            <RefreshCw className="h-4 w-4" />
            <span>{t.common.retry}</span>
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-6 lg:col-span-7">
            {/* Status & Role Action Controls */}
            <div className="mm-card p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`inline-flex rounded-full border px-3 py-1 text-xs font-bold ${getStatusBadgeStyle(delivery.status)}`}
                  >
                    {formatStatusLabel(delivery.status, language)}
                  </span>
                  <span className="rounded-full bg-forest-50 px-2.5 py-0.5 text-[11px] font-bold text-forest">
                    {delivery.delivery_method === 'buyer_pickup'
                      ? t.logistics.methodBuyerPickup
                      : t.logistics.methodTransporterDelivery}
                  </span>
                </div>

                <div className="flex flex-wrap gap-2">
                  <LiveSyncPill lastUpdatedAt={lastUpdatedAt} isSyncing={isSyncing} />
                  {canAdminAssign && (
                    <button
                      type="button"
                      onClick={() => setModalKind('admin_assign')}
                      className="mm-btn-primary text-xs"
                    >
                      <Truck className="h-4 w-4" />
                      <span>{t.logistics.assignTransporterBtn}</span>
                    </button>
                  )}
                  {canAdminReassign && (
                    <button
                      type="button"
                      onClick={() => setModalKind('admin_reassign')}
                      className="mm-btn-secondary text-xs"
                    >
                      <Truck className="h-4 w-4" />
                      <span>{t.logistics.reassignTransporterBtn}</span>
                    </button>
                  )}
                  {canFarmerReady && (
                    <button
                      type="button"
                      onClick={() => setModalKind('farmer_ready')}
                      className="mm-btn-primary text-xs"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      <span>{t.logistics.markReadyBtn}</span>
                    </button>
                  )}
                  {canFarmerHandover && (
                    <button
                      type="button"
                      onClick={() => setModalKind('farmer_handover')}
                      className="mm-btn-primary text-xs"
                    >
                      <FileCheck2 className="h-4 w-4" />
                      <span>{t.logistics.recordHandoverBtn}</span>
                    </button>
                  )}
                  {canTransporterAck && (
                    <button
                      type="button"
                      onClick={() => setModalKind('transporter_ack')}
                      className="mm-btn-secondary text-xs"
                    >
                      <span>{t.logistics.acknowledgeBtn}</span>
                    </button>
                  )}
                  {canTransporterPickup && (
                    <button
                      type="button"
                      onClick={() => setModalKind('transporter_pickup')}
                      className="mm-btn-primary text-xs"
                    >
                      <span>{t.logistics.confirmPickupBtn}</span>
                    </button>
                  )}
                  {canTransporterTransit && (
                    <button
                      type="button"
                      onClick={() => setModalKind('transporter_transit')}
                      className="mm-btn-primary text-xs"
                    >
                      <span>{t.logistics.markTransitBtn}</span>
                    </button>
                  )}
                  {canTransporterAttemptOrProof && (
                    <>
                      <button
                        type="button"
                        onClick={() => setModalKind('transporter_attempt')}
                        className="mm-btn-secondary text-xs"
                      >
                        <span>{t.logistics.recordAttemptBtn}</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => setModalKind('transporter_proof')}
                        className="mm-btn-primary text-xs"
                      >
                        <FileCheck2 className="h-4 w-4" />
                        <span>{t.logistics.submitProofBtn}</span>
                      </button>
                    </>
                  )}
                  {canBuyerConfirmReceipt && (
                    <button
                      type="button"
                      onClick={() => setModalKind('confirm_receipt')}
                      className="mm-btn-primary text-xs"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      <span>{t.logistics.confirmReceiptBtn}</span>
                    </button>
                  )}
                  {canReschedule && (
                    <button
                      type="button"
                      onClick={() => setModalKind('reschedule')}
                      className="mm-btn-secondary text-xs"
                    >
                      <Calendar className="h-4 w-4" />
                      <span>{t.logistics.rescheduleBtn}</span>
                    </button>
                  )}
                  {canCancel && (
                    <button
                      type="button"
                      onClick={() => setModalKind('cancel')}
                      className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-bold text-red-700 hover:bg-red-100"
                    >
                      <XCircle className="h-4 w-4" />
                      <span>{t.logistics.cancelDeliveryBtn}</span>
                    </button>
                  )}
                </div>
              </div>

              <p className="text-[11px] text-slate-500">{t.logistics.noFakeGpsNote}</p>

              <div className="border-t border-slate-100 pt-3">
                <OrderDeliveryStepper
                  deliveryStatus={delivery.status}
                  hasTransporter={Boolean(delivery.transporter)}
                  paymentStatus="paid"
                  timestamps={{
                    acceptedAt: delivery.created_at,
                    assignedAt: delivery.transporter_acknowledged_at ?? delivery.scheduled_pickup_at,
                    pickedUpAt: delivery.pickup_confirmed_at ?? delivery.dispatched_at,
                    deliveredAt: delivery.delivered_at ?? delivery.completed_at,
                  }}
                />
              </div>
            </div>

            {/* Handover & Delivery Proofs */}
            <div className="mm-card p-5 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-base font-bold text-forest-900">{t.logistics.proofsTitle}</h2>
              </div>
              <p className="text-[11px] text-slate-500">{t.logistics.noProofStorageNote}</p>

              {delivery.proofs.length === 0 ? (
                <p className="text-xs text-slate-500">{t.logistics.emptyProofs}</p>
              ) : (
                <div className="space-y-2">
                  {delivery.proofs.map((proof) => (
                    <div
                      key={proof.id}
                      className="rounded-xl border border-slate-100 bg-offwhite/80 p-3 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-extrabold text-forest-900">
                          {formatStatusLabel(proof.proof_type, language)} • Ref: {proof.reference_code}
                        </span>
                        <span className="text-[11px] font-semibold text-slate-500">
                          {new Date(proof.created_at).toLocaleString('en-IN')}
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] font-semibold text-forest uppercase">
                        {proof.actor_role} ({proof.uploaded_by_name})
                      </p>
                      {proof.storage_reference && (
                        <p className="mt-1 text-slate-700">Doc Ref: {proof.storage_reference}</p>
                      )}
                      {proof.note && <p className="mt-1 text-slate-700">{proof.note}</p>}
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Append-Only Delivery Timeline */}
            <div className="mm-card p-5">
              <div className="flex items-center gap-2">
                <Clock className="h-4 w-4 text-forest" />
                <h2 className="text-base font-bold text-forest-900">{t.logistics.timelineTitle}</h2>
              </div>
              <ol className="mt-4 space-y-3">
                {delivery.history.map((event) => (
                  <li
                    key={event.id}
                    className="rounded-xl border border-slate-100 bg-offwhite/70 p-3.5 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-extrabold text-forest-900">
                        {event.previous_status
                          ? `${formatStatusLabel(event.previous_status, language)} → ${formatStatusLabel(event.new_status, language)}`
                          : formatStatusLabel(event.new_status, language)}
                      </span>
                      <span className="text-[11px] font-semibold text-slate-500">
                        {new Date(event.created_at).toLocaleString('en-IN')}
                      </span>
                    </div>
                    <p className="mt-1 text-[10px] font-bold uppercase tracking-wide text-forest">
                      {event.actor_role} • {formatStatusLabel(event.event_type, language)}
                    </p>
                    {event.note && <p className="mt-1 text-slate-700">{event.note}</p>}
                  </li>
                ))}
              </ol>
            </div>
          </div>

          {/* Right Column: Pickup Snapshot, Destination Snapshot, Schedule, Transporter */}
          <div className="space-y-6 lg:col-span-5">
            <div className="mm-card p-5 space-y-3 text-xs">
              <div className="flex items-center gap-2 text-sm font-bold text-forest-900">
                <MapPin className="h-4 w-4 text-forest" />
                <span>{t.logistics.pickupLocationTitle}</span>
              </div>
              <div className="rounded-xl bg-offwhite p-3.5 space-y-1">
                <p className="font-bold text-forest-900">
                  {delivery.pickup_address_snapshot.contact_name}
                </p>
                <p className="text-slate-700">{delivery.pickup_address_snapshot.address_line}</p>
                <p className="text-slate-600">
                  {delivery.pickup_address_snapshot.district},{' '}
                  {delivery.pickup_address_snapshot.state}
                </p>
              </div>

              {delivery.delivery_address_snapshot && (
                <>
                  <div className="flex items-center gap-2 pt-2 text-sm font-bold text-forest-900">
                    <MapPin className="h-4 w-4 text-leaf-600" />
                    <span>{t.logistics.destinationTitle}</span>
                  </div>
                  <div className="rounded-xl bg-offwhite p-3.5 space-y-1">
                    {delivery.delivery_address_snapshot.label && (
                      <p className="text-[11px] font-bold uppercase text-forest">
                        {delivery.delivery_address_snapshot.label}
                      </p>
                    )}
                    {delivery.delivery_address_snapshot.recipient_name && (
                      <p className="font-bold text-forest-900">
                        {delivery.delivery_address_snapshot.recipient_name}
                        {delivery.delivery_address_snapshot.recipient_phone
                          ? ` • ${delivery.delivery_address_snapshot.recipient_phone}`
                          : ''}
                      </p>
                    )}
                    <p className="text-slate-700">{delivery.delivery_address_snapshot.address_line}</p>
                    <p className="text-slate-600">
                      {delivery.delivery_address_snapshot.district},{' '}
                      {delivery.delivery_address_snapshot.state}
                      {delivery.delivery_address_snapshot.postal_code
                        ? ` — ${delivery.delivery_address_snapshot.postal_code}`
                        : ''}
                    </p>
                  </div>
                </>
              )}
            </div>

            <div className="mm-card p-5 space-y-2 text-xs">
              <h2 className="text-sm font-bold text-forest-900">{t.logistics.scheduleTitle}</h2>
              <div className="rounded-xl bg-offwhite p-3.5 space-y-1.5">
                <p>
                  <span className="text-slate-500">Scheduled Pickup: </span>
                  <span className="font-semibold text-slate-800">
                    {delivery.scheduled_pickup_at
                      ? new Date(delivery.scheduled_pickup_at).toLocaleString('en-IN')
                      : '—'}
                  </span>
                </p>
                <p>
                  <span className="text-slate-500">Expected Delivery: </span>
                  <span className="font-semibold text-slate-800">
                    {delivery.scheduled_delivery_at
                      ? new Date(delivery.scheduled_delivery_at).toLocaleString('en-IN')
                      : '—'}
                  </span>
                </p>
                {delivery.delivery_instructions && (
                  <p>
                    <span className="text-slate-500">Instructions: </span>
                    <span className="font-semibold text-slate-800">
                      {delivery.delivery_instructions}
                    </span>
                  </p>
                )}
              </div>
            </div>

            <div className="mm-card p-5 space-y-2 text-xs">
              <h2 className="text-sm font-bold text-forest-900">
                {t.logistics.transporterCardTitle}
              </h2>
              {delivery.delivery_method === 'buyer_pickup' ? (
                <p className="text-slate-600">{t.logistics.methodBuyerPickupDesc}</p>
              ) : delivery.transporter ? (
                <div className="rounded-xl bg-offwhite p-3.5 space-y-1">
                  <p className="text-sm font-extrabold text-forest-900">
                    {delivery.transporter.display_name}
                  </p>
                  <p className="font-semibold text-slate-700">
                    {delivery.transporter.transport_business_name}
                  </p>
                  <p className="text-slate-600">
                    {formatStatusLabel(delivery.transporter.vehicle_type, language)} •{' '}
                    {delivery.transporter.vehicle_registration_ref}
                  </p>
                  {delivery.transporter.phone_number && (
                    <p className="font-semibold text-forest">
                      Phone: {delivery.transporter.phone_number}
                    </p>
                  )}
                </div>
              ) : (
                <p className="text-amber-700 font-semibold">{t.logistics.noTransporterYet}</p>
              )}
            </div>
          </div>
        </div>
      )}

      <Modal
        isOpen={Boolean(modalKind)}
        onClose={closeModal}
        title={modalKind ? formatStatusLabel(modalKind, language) : ''}
        footer={
          <>
            <button
              type="button"
              disabled={submitting}
              onClick={closeModal}
              className="mm-btn-secondary"
            >
              {t.orders.cancelAction}
            </button>
            <button
              type="button"
              disabled={submitting}
              onClick={() => void handleModalSubmit()}
              className="mm-btn-primary"
            >
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              <span>{t.orders.confirmAction}</span>
            </button>
          </>
        }
      >
        <div className="space-y-3 text-xs text-slate-700">
          {(modalKind === 'admin_assign' || modalKind === 'admin_reassign') && (
            <div>
              <label className="mb-1 block font-semibold">Select Active Transporter</label>
              <select
                value={selectedTransporterId}
                onChange={(e) => setSelectedTransporterId(e.target.value)}
                className="mm-input"
              >
                {transporters.map((tp) => (
                  <option key={tp.user_id} value={tp.user_id}>
                    {tp.display_name} — {tp.transport_business_name} ({tp.vehicle_registration_ref}) [
                    {tp.service_regions.join(', ')}]
                  </option>
                ))}
              </select>
            </div>
          )}

          {(modalKind === 'reschedule' ||
            modalKind === 'admin_assign' ||
            modalKind === 'admin_reassign') && (
            <>
              <div>
                <label className="mb-1 block font-semibold">
                  {t.logistics.scheduledPickupLabel}
                </label>
                <input
                  type="datetime-local"
                  value={pickupDateInput}
                  onChange={(e) => setPickupDateInput(e.target.value)}
                  className="mm-input"
                />
              </div>
              <div>
                <label className="mb-1 block font-semibold">
                  {t.logistics.scheduledDeliveryLabel}
                </label>
                <input
                  type="datetime-local"
                  value={deliveryDateInput}
                  onChange={(e) => setDeliveryDateInput(e.target.value)}
                  className="mm-input"
                />
              </div>
            </>
          )}

          {modalKind === 'transporter_attempt' && (
            <div>
              <label className="mb-1 block font-semibold">{t.logistics.attemptOutcomeLabel}</label>
              <select
                value={attemptOutcome}
                onChange={(e) =>
                  setAttemptOutcome(
                    e.target.value as 'attempted_failed' | 'permanently_failed'
                  )
                }
                className="mm-input"
              >
                <option value="attempted_failed">{t.logistics.attemptRetryable}</option>
                <option value="permanently_failed">{t.logistics.attemptPermanentFail}</option>
              </select>
            </div>
          )}

          {(modalKind === 'transporter_proof' ||
            modalKind === 'farmer_handover' ||
            modalKind === 'transporter_pickup' ||
            modalKind === 'confirm_receipt') && (
            <div>
              <label className="mb-1 block font-semibold">{t.logistics.proofRefCodeLabel}</label>
              <input
                type="text"
                required={modalKind === 'transporter_proof'}
                maxLength={120}
                placeholder="e.g., POD-2026-001"
                value={refCodeInput}
                onChange={(e) => setRefCodeInput(e.target.value)}
                className="mm-input"
              />
            </div>
          )}

          {modalKind === 'transporter_proof' && (
            <div>
              <label className="mb-1 block font-semibold">
                {t.logistics.proofStorageRefLabel}
              </label>
              <input
                type="text"
                maxLength={300}
                placeholder="Receipt / gate pass document ID"
                value={storageRefInput}
                onChange={(e) => setStorageRefInput(e.target.value)}
                className="mm-input"
              />
            </div>
          )}

          <div>
            <label className="mb-1 block font-semibold">Note / Remarks</label>
            <input
              type="text"
              maxLength={500}
              required={modalKind === 'transporter_attempt'}
              value={noteInput}
              onChange={(e) => setNoteInput(e.target.value)}
              className="mm-input"
            />
          </div>
        </div>
      </Modal>
    </DashboardLayout>
  );
};
