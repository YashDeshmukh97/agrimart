import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  Building2,
  CheckCircle2,
  Loader2,
  MapPin,
  RefreshCw,
  Repeat,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import {
  acceptBidAsFarmer,
  BidDetail,
  getFarmerBidDetail,
  rejectBidAsFarmer,
  submitFarmerCounteroffer,
} from '../../api/bids';
import { ApiError } from '../../api/client';
import { NegotiationTimeline } from '../../components/bidding/NegotiationTimeline';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { Modal } from '../../components/ui/Modal';
import { PageHeader } from '../../components/ui/PageHeader';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { getFarmerOrderDetailPath, ROUTES } from '../../routes/routeConfig';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

type FarmerConfirmAction = 'accept' | 'reject' | null;

export const FarmerBidDetailPage: React.FC = () => {
  const { bidId } = useParams<{ bidId: string }>();
  const { t } = useLanguage();
  const { showToast } = useToast();

  const [bid, setBid] = useState<BidDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [counterPrice, setCounterPrice] = useState('');
  const [counterQty, setCounterQty] = useState('');
  const [counterNote, setCounterNote] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const [confirmModal, setConfirmModal] = useState<FarmerConfirmAction>(null);
  const [decisionNote, setDecisionNote] = useState('');

  const loadBid = useCallback(async () => {
    if (!bidId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await getFarmerBidDetail(bidId);
      setBid(data);
      setCounterPrice(String(Number(data.crop.asking_price_per_unit)));
      setCounterQty(String(Number(data.quantity_requested)));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load bid details.');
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

  const canActOnBuyerOffer =
    bid !== null &&
    ['pending', 'countered'].includes(bid.status) &&
    bid.last_actor_role === 'buyer';

  const canReject = bid !== null && ['pending', 'countered'].includes(bid.status);

  const originalOffer = bid?.negotiation_history[0] ?? null;

  const handleSendCounter = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!bid || submitting) return;

    const priceNum = Number(counterPrice);
    const qtyNum = Number(counterQty);
    if (!Number.isFinite(priceNum) || priceNum <= 0 || !Number.isFinite(qtyNum) || qtyNum <= 0) {
      showToast({
        type: 'error',
        title: 'Validation Error',
        description: 'Counteroffer price and quantity must be positive.',
      });
      return;
    }

    setSubmitting(true);
    try {
      const updated = await submitFarmerCounteroffer(bid.id, {
        proposed_price_per_unit: priceNum,
        proposed_quantity: qtyNum,
        message: counterNote.trim() || null,
      });
      setBid(updated);
      setCounterNote('');
      showToast({
        type: 'success',
        title: 'Counteroffer Sent',
        description: `Sent ${formatINR(priceNum)}/${bid.crop.unit} to buyer.`,
      });
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Counteroffer Failed',
        description: err instanceof ApiError ? err.message : 'Could not send counteroffer.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleConfirmDecision = async () => {
    if (!bid || !confirmModal || submitting) return;
    setSubmitting(true);
    try {
      const updated =
        confirmModal === 'accept'
          ? await acceptBidAsFarmer(bid.id, decisionNote.trim() || null)
          : await rejectBidAsFarmer(bid.id, decisionNote.trim() || null);
      setBid(updated);
      setConfirmModal(null);
      setDecisionNote('');
      showToast({
        type: 'success',
        title: confirmModal === 'accept' ? 'Bid Accepted' : 'Bid Rejected',
        description: `Status updated to ${formatStatusLabel(updated.status)}.`,
      });
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Action Failed',
        description: err instanceof ApiError ? err.message : 'Request failed.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <DashboardLayout role="farmer">
      <PageHeader
        title={bid ? `${bid.crop.crop_name} — ${bid.buyer.display_name}` : t.bidding.farmerBidsTitle}
        subtitle={
          bid
            ? `${bid.buyer.business_name || bid.buyer.district} • ${formatStatusLabel(bid.status)}`
            : ''
        }
        actions={
          <Link to={ROUTES.FARMER.BIDS} className="mm-btn-secondary">
            <ArrowLeft className="h-4 w-4" />
            <span>{t.bidding.backToIncomingBids}</span>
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
            {bid.order_id && bid.order_number ? (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-sm">
                <div>
                  <p className="font-extrabold text-emerald-900">
                    {t.orders.convertedOrderBadge}: {bid.order_number}
                  </p>
                  <p className="mt-0.5 text-xs text-emerald-800">{t.bidding.noOrdersYetNote}</p>
                </div>
                <Link
                  to={getFarmerOrderDetailPath(bid.order_id)}
                  className="mm-btn-primary text-xs"
                >
                  <span>{t.orders.viewOrderBtn}</span>
                </Link>
              </div>
            ) : bid.awaiting_order_processing ? (
              <div className="rounded-2xl border border-leaf-300 bg-leaf-50 p-4 text-sm">
                <p className="font-extrabold text-forest-900">{t.bidding.awaitingOrderBadge}</p>
                <p className="mt-1 text-xs text-slate-700">{t.bidding.noOrdersYetNote}</p>
              </div>
            ) : isTerminal ? (
              <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 text-xs font-semibold text-slate-700">
                {t.bidding.terminalNotice}
              </div>
            ) : null}

            <NegotiationTimeline events={bid.negotiation_history} unit={bid.crop.unit} />
          </div>

          <div className="space-y-6 lg:col-span-5">
            {/* Crop & Offer Comparison */}
            <div className="mm-card p-5">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-base font-bold text-forest-900">{bid.crop.crop_name}</h2>
                <span
                  className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(bid.status)}`}
                >
                  {formatStatusLabel(bid.status)}
                </span>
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
                {originalOffer && (
                  <div>
                    <p className="text-slate-500">{t.bidding.originalOfferLabel}</p>
                    <p className="font-bold text-slate-800">
                      {formatINR(Number(originalOffer.proposed_price_per_unit))}/{bid.crop.unit}
                    </p>
                  </div>
                )}
                <div>
                  <p className="text-slate-500">{t.cropDetail.askingRate}</p>
                  <p className="font-bold text-slate-800">
                    {formatINR(Number(bid.crop.asking_price_per_unit))}/{bid.crop.unit}
                  </p>
                </div>
              </div>
            </div>

            {/* Public Buyer Profile Card (Zero PII) */}
            <div className="mm-card p-5">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-bold text-forest-900">{t.bidding.buyerCardTitle}</h2>
                <span
                  className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(bid.buyer.verification_status)}`}
                >
                  <ShieldCheck className="h-3.5 w-3.5" />
                  <span>{formatStatusLabel(bid.buyer.verification_status)}</span>
                </span>
              </div>

              <div className="mt-3 space-y-2 rounded-xl bg-offwhite p-3.5 text-xs">
                <p className="font-bold text-forest-900">{bid.buyer.display_name}</p>
                {bid.buyer.business_name && (
                  <p className="inline-flex items-center gap-1.5 text-slate-700">
                    <Building2 className="h-3.5 w-3.5 text-leaf-600" />
                    <span>
                      {bid.buyer.business_name}
                      {bid.buyer.business_type
                        ? ` (${bid.buyer.business_type.replace('_', ' ')})`
                        : ''}
                    </span>
                  </p>
                )}
                <p className="inline-flex items-center gap-1.5 text-slate-600">
                  <MapPin className="h-3.5 w-3.5 text-leaf-600" />
                  <span>
                    {bid.buyer.district}, {bid.buyer.state}
                  </span>
                </p>
              </div>
            </div>

            {/* Farmer Decision & Counteroffer Panel */}
            <div className="mm-card space-y-4 p-5">
              {canActOnBuyerOffer ? (
                <>
                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    <button
                      type="button"
                      disabled={submitting}
                      onClick={() => setConfirmModal('accept')}
                      className="mm-btn-primary w-full text-xs"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      <span>{t.bidding.acceptOffer}</span>
                    </button>
                    <button
                      type="button"
                      disabled={submitting}
                      onClick={() => setConfirmModal('reject')}
                      className="inline-flex min-h-[44px] w-full items-center justify-center gap-1.5 rounded-xl border border-red-200 bg-red-50 px-4 py-2 text-xs font-bold text-red-700 hover:bg-red-100"
                    >
                      <XCircle className="h-4 w-4" />
                      <span>{t.bidding.rejectBid}</span>
                    </button>
                  </div>

                  <form
                    onSubmit={(e) => void handleSendCounter(e)}
                    className="space-y-3 border-t border-slate-100 pt-4"
                  >
                    <h3 className="flex items-center gap-1.5 text-sm font-bold text-forest-900">
                      <Repeat className="h-4 w-4 text-gold-600" />
                      <span>{t.bidding.sendCounteroffer}</span>
                    </h3>

                    <div className="grid grid-cols-2 gap-2.5">
                      <div>
                        <label htmlFor="fc-price" className="mb-1 block text-xs font-semibold text-slate-600">
                          {t.bidding.counterPriceLabel}
                        </label>
                        <input
                          id="fc-price"
                          type="number"
                          min="0.01"
                          step="0.01"
                          required
                          value={counterPrice}
                          onChange={(e) => setCounterPrice(e.target.value)}
                          className="mm-input"
                        />
                      </div>
                      <div>
                        <label htmlFor="fc-qty" className="mb-1 block text-xs font-semibold text-slate-600">
                          {t.bidding.counterQtyLabel} ({bid.crop.unit})
                        </label>
                        <input
                          id="fc-qty"
                          type="number"
                          min="0.001"
                          max={Number(bid.crop.available_quantity)}
                          step="0.001"
                          required
                          value={counterQty}
                          onChange={(e) => setCounterQty(e.target.value)}
                          className="mm-input"
                        />
                      </div>
                    </div>

                    <div>
                      <label htmlFor="fc-note" className="mb-1 block text-xs font-semibold text-slate-600">
                        {t.bidding.counterNoteLabel}
                      </label>
                      <input
                        id="fc-note"
                        type="text"
                        maxLength={500}
                        value={counterNote}
                        onChange={(e) => setCounterNote(e.target.value)}
                        className="mm-input"
                      />
                    </div>

                    <button
                      type="submit"
                      disabled={submitting}
                      className="mm-btn-gold w-full text-xs"
                    >
                      {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
                      <span>{t.bidding.sendCounteroffer}</span>
                    </button>
                  </form>
                </>
              ) : !isTerminal ? (
                <div className="space-y-3">
                  <p className="rounded-xl bg-offwhite px-3.5 py-2.5 text-xs font-semibold text-slate-700">
                    {t.bidding.awaitingCounterpartyTurn}
                  </p>
                  {canReject && (
                    <button
                      type="button"
                      disabled={submitting}
                      onClick={() => setConfirmModal('reject')}
                      className="inline-flex min-h-[42px] w-full items-center justify-center gap-1.5 rounded-xl border border-red-200 bg-red-50 px-4 py-2 text-xs font-bold text-red-700 hover:bg-red-100"
                    >
                      <XCircle className="h-4 w-4" />
                      <span>{t.bidding.rejectBid}</span>
                    </button>
                  )}
                </div>
              ) : null}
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
        title={
          confirmModal === 'accept'
            ? t.bidding.confirmAcceptTitle
            : t.bidding.confirmRejectTitle
        }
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
          <p className="text-slate-700">
            {confirmModal === 'accept'
              ? t.bidding.confirmAcceptDesc
              : t.bidding.confirmRejectDesc}
          </p>
          <div>
            <label htmlFor="farmer-decision-note" className="mb-1 block text-xs font-semibold text-slate-600">
              {t.bidding.counterNoteLabel}
            </label>
            <input
              id="farmer-decision-note"
              type="text"
              maxLength={500}
              value={decisionNote}
              onChange={(e) => setDecisionNote(e.target.value)}
              className="mm-input"
            />
          </div>
        </div>
      </Modal>
    </DashboardLayout>
  );
};
