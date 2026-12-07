import React, { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Loader2,
  PackageCheck,
  RefreshCw,
  Repeat,
  XCircle,
} from 'lucide-react';
import {
  acceptFarmerCounteroffer,
  BidDetail,
  getBuyerBidDetail,
  rejectFarmerCounteroffer,
  submitBuyerCounteroffer,
  withdrawBuyerBid,
} from '../../api/bids';
import { ApiError } from '../../api/client';
import { convertBidToOrder } from '../../api/orders';
import { NegotiationTimeline } from '../../components/bidding/NegotiationTimeline';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { CropImage } from '../../components/ui/CropImage';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { Modal } from '../../components/ui/Modal';
import { PageHeader } from '../../components/ui/PageHeader';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { getBuyerOrderDetailPath, getMarketplaceDetailPath, ROUTES } from '../../routes/routeConfig';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

type ConfirmAction = 'accept_counter' | 'reject_counter' | 'withdraw' | null;

export const BuyerBidDetailPage: React.FC = () => {
  const { bidId } = useParams<{ bidId: string }>();
  const navigate = useNavigate();
  const { t } = useLanguage();
  const { showToast } = useToast();

  const [bid, setBid] = useState<BidDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [revisePrice, setRevisePrice] = useState('');
  const [reviseQty, setReviseQty] = useState('');
  const [reviseNote, setReviseNote] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const [confirmModal, setConfirmModal] = useState<ConfirmAction>(null);
  const [decisionNote, setDecisionNote] = useState('');

  const [deliveryAddress, setDeliveryAddress] = useState('');
  const [deliveryDistrict, setDeliveryDistrict] = useState('');
  const [deliveryState, setDeliveryState] = useState('');
  const [logisticsNotes, setLogisticsNotes] = useState('');
  const [createOrderModalOpen, setCreateOrderModalOpen] = useState(false);
  const [creatingOrder, setCreatingOrder] = useState(false);

  const loadBid = useCallback(async () => {
    if (!bidId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await getBuyerBidDetail(bidId);
      setBid(data);
      setRevisePrice(String(Number(data.offered_price_per_unit)));
      setReviseQty(String(Number(data.quantity_requested)));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load bid negotiation.');
    } finally {
      setLoading(false);
    }
  }, [bidId]);

  useEffect(() => {
    void loadBid();
  }, [loadBid]);

  const isTerminal =
    bid !== null &&
    ['accepted', 'rejected', 'withdrawn', 'expired'].includes(bid.status);

  const canRespondToFarmerCounter =
    bid !== null &&
    bid.status === 'countered' &&
    bid.last_actor_role === 'farmer' &&
    Boolean(bid.latest_negotiation_id);

  const canWithdraw = bid !== null && ['pending', 'countered'].includes(bid.status);

  const handleReviseOffer = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!bid || submitting) return;

    const priceNum = Number(revisePrice);
    const qtyNum = Number(reviseQty);
    if (!Number.isFinite(priceNum) || priceNum <= 0 || !Number.isFinite(qtyNum) || qtyNum <= 0) {
      showToast({
        type: 'error',
        title: 'Validation Error',
        description: 'Proposed price and quantity must be positive numbers.',
      });
      return;
    }

    setSubmitting(true);
    try {
      const updated = await submitBuyerCounteroffer(bid.id, {
        proposed_price_per_unit: priceNum,
        proposed_quantity: qtyNum,
        message: reviseNote.trim() || null,
      });
      setBid(updated);
      setReviseNote('');
      showToast({
        type: 'success',
        title: 'Revised Offer Sent',
        description: `${formatINR(priceNum)}/${bid.crop.unit} submitted to farmer.`,
      });
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Failed to Submit Revised Offer',
        description: err instanceof ApiError ? err.message : 'Request failed.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleConfirmDecision = async () => {
    if (!bid || !confirmModal || submitting) return;
    setSubmitting(true);
    try {
      let updated: BidDetail;
      if (confirmModal === 'accept_counter' && bid.latest_negotiation_id) {
        updated = await acceptFarmerCounteroffer(
          bid.id,
          bid.latest_negotiation_id,
          decisionNote.trim() || null
        );
      } else if (confirmModal === 'reject_counter' && bid.latest_negotiation_id) {
        updated = await rejectFarmerCounteroffer(
          bid.id,
          bid.latest_negotiation_id,
          decisionNote.trim() || null
        );
      } else {
        updated = await withdrawBuyerBid(bid.id, decisionNote.trim() || null);
      }
      setBid(updated);
      setConfirmModal(null);
      setDecisionNote('');
      showToast({
        type: 'success',
        title: 'Bid Updated',
        description: `Status is now ${formatStatusLabel(updated.status)}.`,
      });
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Action Failed',
        description: err instanceof ApiError ? err.message : 'Could not update bid.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleCreateOrder = async () => {
    if (!bid || creatingOrder) return;
    setCreatingOrder(true);
    try {
      const order = await convertBidToOrder(bid.id, {
        delivery_address: deliveryAddress.trim() || null,
        delivery_district: deliveryDistrict.trim() || null,
        delivery_state: deliveryState.trim() || null,
        logistics_notes: logisticsNotes.trim() || null,
      });
      setCreateOrderModalOpen(false);
      showToast({
        type: 'success',
        title: t.orders.orderSuccess,
        description: `${order.order_number} (${formatINR(Number(order.total_amount))})`,
      });
      navigate(getBuyerOrderDetailPath(order.id));
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Order Creation Failed',
        description: err instanceof ApiError ? err.message : 'Unable to convert bid into an order.',
      });
    } finally {
      setCreatingOrder(false);
    }
  };

  const modalTitle =
    confirmModal === 'accept_counter'
      ? t.bidding.confirmAcceptTitle
      : confirmModal === 'reject_counter'
        ? t.bidding.confirmRejectTitle
        : t.bidding.confirmWithdrawTitle;

  const modalDesc =
    confirmModal === 'accept_counter'
      ? t.bidding.confirmAcceptDesc
      : confirmModal === 'reject_counter'
        ? t.bidding.confirmRejectDesc
        : t.bidding.confirmWithdrawDesc;

  return (
    <DashboardLayout role="buyer">
      <PageHeader
        title={bid ? `${bid.crop.crop_name} — ${t.bidding.historyTitle}` : t.bidding.myBidsTitle}
        subtitle={bid ? `${bid.farmer.display_name} • ${bid.crop.district}, ${bid.crop.state}` : ''}
        actions={
          <Link to={ROUTES.BUYER.BIDS} className="mm-btn-secondary">
            <ArrowLeft className="h-4 w-4" />
            <span>{t.bidding.backToMyBids}</span>
          </Link>
        }
      />

      {loading ? (
        <LoadingSpinner label={t.common.loadingData} />
      ) : error || !bid ? (
        <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
          <AlertCircle className="h-8 w-8 text-red-600" />
          <p className="mt-3 text-sm font-bold text-slate-900">{error ?? 'Bid not found'}</p>
          <button type="button" onClick={() => void loadBid()} className="mm-btn-primary mt-4">
            <RefreshCw className="h-4 w-4" />
            <span>{t.common.retry}</span>
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-6 lg:col-span-7">
            {/* Accepted Agreement / Order Conversion / Terminal Notice */}
            {bid.order_id && bid.order_number ? (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-sm">
                <div>
                  <p className="font-extrabold text-emerald-900">
                    {t.orders.convertedOrderBadge}: {bid.order_number}
                  </p>
                  <p className="mt-0.5 text-xs text-emerald-800">{t.bidding.noOrdersYetNote}</p>
                </div>
                <Link
                  to={getBuyerOrderDetailPath(bid.order_id)}
                  className="mm-btn-primary text-xs"
                >
                  <PackageCheck className="h-4 w-4" />
                  <span>{t.orders.viewOrderBtn}</span>
                </Link>
              </div>
            ) : bid.awaiting_order_processing ? (
              <div className="mm-card border-2 border-leaf-300 bg-leaf-50/60 p-5">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <span className="inline-flex rounded-full bg-leaf-100 px-2.5 py-0.5 text-[11px] font-bold text-forest-900">
                      {t.orders.awaitingOrderBadge}
                    </span>
                    <h2 className="mt-2 text-base font-extrabold text-forest-900">
                      {t.orders.convertCardTitle}
                    </h2>
                    <p className="mt-1 text-xs text-slate-700">{t.orders.convertCardDesc}</p>
                  </div>
                  <PackageCheck className="h-6 w-6 shrink-0 text-forest" />
                </div>

                <div className="mt-4 grid grid-cols-2 gap-3 rounded-xl bg-white p-3.5 text-xs sm:grid-cols-3">
                  <div>
                    <p className="text-slate-500">{t.orders.agreedPriceLabel}</p>
                    <p className="font-extrabold text-forest">
                      {formatINR(Number(bid.offered_price_per_unit))}/{bid.crop.unit}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-500">{t.orders.quantityLabel}</p>
                    <p className="font-extrabold text-forest-900">
                      {Number(bid.quantity_requested)} {bid.crop.unit}
                    </p>
                  </div>
                  <div className="col-span-2 sm:col-span-1">
                    <p className="text-slate-500">{t.orders.totalAmountLabel}</p>
                    <p className="font-extrabold text-forest-900">
                      {formatINR(Number(bid.total_amount))}
                    </p>
                  </div>
                </div>

                <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="sm:col-span-2">
                    <label
                      htmlFor="order-delivery-address"
                      className="mb-1 block text-xs font-semibold text-slate-700"
                    >
                      {t.orders.deliveryAddressLabel}
                    </label>
                    <input
                      id="order-delivery-address"
                      type="text"
                      maxLength={300}
                      value={deliveryAddress}
                      onChange={(e) => setDeliveryAddress(e.target.value)}
                      placeholder={t.orders.deliveryAddressPlaceholder}
                      className="mm-input bg-white"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="order-delivery-district"
                      className="mb-1 block text-xs font-semibold text-slate-700"
                    >
                      {t.orders.districtLabel}
                    </label>
                    <input
                      id="order-delivery-district"
                      type="text"
                      maxLength={100}
                      value={deliveryDistrict}
                      onChange={(e) => setDeliveryDistrict(e.target.value)}
                      placeholder={bid.crop.district}
                      className="mm-input bg-white"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="order-delivery-state"
                      className="mb-1 block text-xs font-semibold text-slate-700"
                    >
                      {t.orders.stateLabel}
                    </label>
                    <input
                      id="order-delivery-state"
                      type="text"
                      maxLength={100}
                      value={deliveryState}
                      onChange={(e) => setDeliveryState(e.target.value)}
                      placeholder={bid.crop.state}
                      className="mm-input bg-white"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label
                      htmlFor="order-logistics-notes"
                      className="mb-1 block text-xs font-semibold text-slate-700"
                    >
                      {t.orders.logisticsNotesLabel}
                    </label>
                    <input
                      id="order-logistics-notes"
                      type="text"
                      maxLength={500}
                      value={logisticsNotes}
                      onChange={(e) => setLogisticsNotes(e.target.value)}
                      placeholder={t.orders.logisticsNotesPlaceholder}
                      className="mm-input bg-white"
                    />
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                  <p className="text-[11px] font-semibold text-slate-600">
                    {t.orders.paymentStatusLabel}: {t.payments.statusPending}
                  </p>
                  <button
                    type="button"
                    disabled={creatingOrder}
                    onClick={() => setCreateOrderModalOpen(true)}
                    className="mm-btn-primary"
                  >
                    <PackageCheck className="h-4 w-4" />
                    <span>{t.orders.createOrderBtn}</span>
                  </button>
                </div>
              </div>
            ) : isTerminal ? (
              <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 text-xs font-semibold text-slate-700">
                {t.bidding.terminalNotice}
              </div>
            ) : null}

            <NegotiationTimeline events={bid.negotiation_history} unit={bid.crop.unit} />
          </div>

          <div className="space-y-6 lg:col-span-5">
            {/* Bid & Crop Overview */}
            <div className="mm-card overflow-hidden">
              <CropImage
                src={bid.crop.image_urls[0]}
                alt={bid.crop.crop_name}
                category={bid.crop.category}
                className="h-40 w-full"
              />
              <div className="p-5">
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(bid.status)}`}
                  >
                    {formatStatusLabel(bid.status)}
                  </span>
                  <Link
                    to={getMarketplaceDetailPath('buyer', bid.crop.id)}
                    className="text-xs font-bold text-forest hover:underline"
                  >
                    {t.cropDetail.cropOverview} →
                  </Link>
                </div>

                <div className="mt-4 grid grid-cols-2 gap-3 rounded-xl bg-offwhite p-4 text-xs">
                  <div>
                    <p className="text-slate-500">{t.bidding.currentOfferLabel}</p>
                    <p className="text-base font-extrabold text-forest">
                      {formatINR(Number(bid.offered_price_per_unit))}/{bid.crop.unit}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-500">{t.bidding.requestedQtyLabel}</p>
                    <p className="text-base font-extrabold text-forest-900">
                      {Number(bid.quantity_requested)} {bid.crop.unit}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-500">Total Value</p>
                    <p className="font-bold text-slate-800">
                      {formatINR(Number(bid.total_amount))}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-500">{t.cropDetail.askingRate}</p>
                    <p className="font-bold text-slate-800">
                      {formatINR(Number(bid.crop.asking_price_per_unit))}/{bid.crop.unit}
                    </p>
                  </div>
                </div>
              </div>
            </div>

            {/* Buyer Negotiation Actions */}
            <div className="mm-card space-y-4 p-5">
              {canRespondToFarmerCounter ? (
                <>
                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    <button
                      type="button"
                      disabled={submitting}
                      onClick={() => setConfirmModal('accept_counter')}
                      className="mm-btn-primary w-full text-xs"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      <span>{t.bidding.acceptCounteroffer}</span>
                    </button>
                    <button
                      type="button"
                      disabled={submitting}
                      onClick={() => setConfirmModal('reject_counter')}
                      className="inline-flex min-h-[44px] w-full items-center justify-center gap-1.5 rounded-xl border border-red-200 bg-red-50 px-4 py-2 text-xs font-bold text-red-700 hover:bg-red-100"
                    >
                      <XCircle className="h-4 w-4" />
                      <span>{t.bidding.rejectCounteroffer}</span>
                    </button>
                  </div>

                  <form
                    onSubmit={(e) => void handleReviseOffer(e)}
                    className="space-y-3 border-t border-slate-100 pt-4"
                  >
                    <h3 className="flex items-center gap-1.5 text-sm font-bold text-forest-900">
                      <Repeat className="h-4 w-4 text-gold-600" />
                      <span>{t.bidding.submitRevisedOffer}</span>
                    </h3>
                    <div className="grid grid-cols-2 gap-2.5">
                      <div>
                        <label htmlFor="rev-price" className="mb-1 block text-xs font-semibold text-slate-600">
                          {t.bidding.counterPriceLabel}
                        </label>
                        <input
                          id="rev-price"
                          type="number"
                          min="0.01"
                          step="0.01"
                          required
                          value={revisePrice}
                          onChange={(e) => setRevisePrice(e.target.value)}
                          className="mm-input"
                        />
                      </div>
                      <div>
                        <label htmlFor="rev-qty" className="mb-1 block text-xs font-semibold text-slate-600">
                          {t.bidding.counterQtyLabel} ({bid.crop.unit})
                        </label>
                        <input
                          id="rev-qty"
                          type="number"
                          min="0.001"
                          max={Number(bid.crop.available_quantity)}
                          step="0.001"
                          required
                          value={reviseQty}
                          onChange={(e) => setReviseQty(e.target.value)}
                          className="mm-input"
                        />
                      </div>
                    </div>
                    <div>
                      <label htmlFor="rev-note" className="mb-1 block text-xs font-semibold text-slate-600">
                        {t.bidding.counterNoteLabel}
                      </label>
                      <input
                        id="rev-note"
                        type="text"
                        maxLength={500}
                        value={reviseNote}
                        onChange={(e) => setReviseNote(e.target.value)}
                        className="mm-input"
                      />
                    </div>
                    <button
                      type="submit"
                      disabled={submitting}
                      className="mm-btn-gold w-full text-xs"
                    >
                      {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
                      <span>{t.bidding.submitRevisedOffer}</span>
                    </button>
                  </form>
                </>
              ) : !isTerminal ? (
                <p className="rounded-xl bg-offwhite px-3.5 py-2.5 text-xs font-semibold text-slate-700">
                  {t.bidding.awaitingCounterpartyTurn}
                </p>
              ) : null}

              {canWithdraw && (
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => setConfirmModal('withdraw')}
                  className="inline-flex min-h-[42px] w-full items-center justify-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50"
                >
                  <XCircle className="h-4 w-4" />
                  <span>{t.bidding.withdrawBid}</span>
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      <Modal
        isOpen={Boolean(confirmModal)}
        onClose={() => {
          setConfirmModal(null);
          setDecisionNote('');
        }}
        title={modalTitle}
        footer={
          <>
            <button
              type="button"
              onClick={() => {
                setConfirmModal(null);
                setDecisionNote('');
              }}
              className="mm-btn-secondary"
            >
              {t.bidding.cancelAction}
            </button>
            <button
              type="button"
              disabled={submitting}
              onClick={() => void handleConfirmDecision()}
              className="mm-btn-primary"
            >
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              <span>{t.bidding.confirmAction}</span>
            </button>
          </>
        }
      >
        <div className="space-y-3 text-sm">
          <p className="text-slate-700">{modalDesc}</p>
          <div>
            <label htmlFor="buyer-decision-note" className="mb-1 block text-xs font-semibold text-slate-600">
              {t.bidding.counterNoteLabel}
            </label>
            <input
              id="buyer-decision-note"
              type="text"
              maxLength={500}
              value={decisionNote}
              onChange={(e) => setDecisionNote(e.target.value)}
              className="mm-input"
            />
          </div>
        </div>
      </Modal>

      <Modal
        isOpen={createOrderModalOpen}
        onClose={() => !creatingOrder && setCreateOrderModalOpen(false)}
        title={t.orders.confirmCreateTitle}
        footer={
          <>
            <button
              type="button"
              disabled={creatingOrder}
              onClick={() => setCreateOrderModalOpen(false)}
              className="mm-btn-secondary"
            >
              {t.orders.cancelAction}
            </button>
            <button
              type="button"
              disabled={creatingOrder}
              onClick={() => void handleCreateOrder()}
              className="mm-btn-primary"
            >
              {creatingOrder && <Loader2 className="h-4 w-4 animate-spin" />}
              <span>{creatingOrder ? t.orders.creatingOrderBtn : t.orders.createOrderBtn}</span>
            </button>
          </>
        }
      >
        <div className="space-y-3 text-sm text-slate-700">
          <p>{t.orders.confirmCreateDesc}</p>
          {bid && (
            <div className="rounded-xl bg-offwhite p-3.5 text-xs space-y-1">
              <p className="font-bold text-forest-900">
                {bid.crop.crop_name} • {Number(bid.quantity_requested)} {bid.crop.unit}
              </p>
              <p>
                {t.orders.agreedPriceLabel}: {formatINR(Number(bid.offered_price_per_unit))}/{bid.crop.unit}
              </p>
              <p className="font-extrabold text-forest">
                {t.orders.totalAmountLabel}: {formatINR(Number(bid.total_amount))}
              </p>
            </div>
          )}
        </div>
      </Modal>
    </DashboardLayout>
  );
};
