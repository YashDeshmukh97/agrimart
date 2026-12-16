import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  Calendar,
  CheckCircle2,
  Gavel,
  Loader2,
  MapPin,
  RefreshCw,
  ShieldCheck,
  Sprout,
  TrendingUp,
  UserCheck,
} from 'lucide-react';
import { BidDetail, placeBid } from '../../api/bids';
import { ApiError } from '../../api/client';
import { getMarketplaceCropDetail, MarketplaceCropDetail } from '../../api/marketplace';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { CropImage } from '../../components/ui/CropImage';
import { DemoDataBadge } from '../../components/ui/DemoDataBadge';
import { FreshnessBadge } from '../../components/ui/FreshnessBadge';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { PageHeader } from '../../components/ui/PageHeader';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import {
  getBuyerBidDetailPath,
  getMarketplacePath,
  ROUTES,
} from '../../routes/routeConfig';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

interface CropDetailPageProps {
  role: 'farmer' | 'buyer';
}

export const CropDetailPage: React.FC<CropDetailPageProps> = ({ role }) => {
  const { cropId } = useParams<{ cropId: string }>();
  const { t, language } = useLanguage();
  const { showToast } = useToast();

  const [crop, setCrop] = useState<MarketplaceCropDetail | null>(null);
  const [selectedImageIdx, setSelectedImageIdx] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Place Bid form state
  const [offeredPrice, setOfferedPrice] = useState('');
  const [requestedQty, setRequestedQty] = useState('');
  const [bidMessage, setBidMessage] = useState('');
  const [bidFormError, setBidFormError] = useState<string | null>(null);
  const [submittingBid, setSubmittingBid] = useState(false);
  const [submittedBid, setSubmittedBid] = useState<BidDetail | null>(null);

  const loadDetail = useCallback(async () => {
    if (!cropId) {
      setError('Invalid crop listing identifier.');
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const data = await getMarketplaceCropDetail(cropId);
      setCrop(data);
      setSelectedImageIdx(0);
      setOfferedPrice((prev) => prev || String(Number(data.min_price_per_unit)));
      setRequestedQty((prev) => prev || String(Number(data.quantity)));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.marketplace.loadError);
    } finally {
      setLoading(false);
    }
  }, [cropId, t.marketplace.loadError]);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  const handlePlaceBid = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!crop || submittingBid) return;
    setBidFormError(null);

    const priceNum = Number(offeredPrice);
    const qtyNum = Number(requestedQty);
    const availableNum = Number(crop.quantity);

    if (!Number.isFinite(priceNum) || priceNum <= 0) {
      setBidFormError('Offered price must be greater than zero.');
      return;
    }
    if (!Number.isFinite(qtyNum) || qtyNum <= 0) {
      setBidFormError('Requested quantity must be greater than zero.');
      return;
    }
    if (qtyNum > availableNum) {
      setBidFormError(
        `Requested quantity cannot exceed available ${availableNum} ${crop.unit}.`
      );
      return;
    }

    setSubmittingBid(true);
    try {
      const created = await placeBid({
        listing_id: crop.id,
        offered_price_per_unit: priceNum,
        quantity_requested: qtyNum,
        message: bidMessage.trim() || null,
      });
      setSubmittedBid(created);
      setBidMessage('');
      showToast({
        type: 'success',
        title: t.bidding.bidSubmittedTitle,
        description: `${formatINR(priceNum, language)}/${crop.unit} × ${qtyNum} ${crop.unit}`,
      });
      await loadDetail();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Unable to submit bid.';
      setBidFormError(msg);
      showToast({
        type: 'error',
        title: 'Bid Failed',
        description: msg,
      });
    } finally {
      setSubmittingBid(false);
    }
  };

  const marketplacePath = getMarketplacePath(role);

  return (
    <DashboardLayout role={role}>
      <PageHeader
        title={crop ? `${crop.crop_name}${crop.variety ? ` (${crop.variety})` : ''}` : t.cropDetail.cropOverview}
        subtitle={
          crop
            ? `${crop.category} • ${crop.district}, ${crop.state}`
            : t.marketplace.buyerSubtitle
        }
        actions={
          <div className="flex flex-wrap gap-2">
            <Link to={marketplacePath} className="mm-btn-secondary">
              <ArrowLeft className="h-4 w-4" />
              <span>{t.cropDetail.backToMarketplace}</span>
            </Link>
            {crop && (
              <Link
                to={`${marketplacePath}?category=${encodeURIComponent(crop.category)}`}
                className="mm-btn-primary"
              >
                <Sprout className="h-4 w-4" />
                <span>{t.cropDetail.browseSimilar}</span>
              </Link>
            )}
          </div>
        }
      />

      {loading ? (
        <LoadingSpinner label={t.cropDetail.loading} />
      ) : error || !crop ? (
        <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
          <AlertCircle className="h-9 w-9 text-red-600" />
          <h2 className="mt-3 text-base font-bold text-slate-900">{t.cropDetail.loadErrorTitle}</h2>
          <p className="mt-1 max-w-md text-sm text-slate-600">{error ?? t.marketplace.loadError}</p>
          <div className="mt-5 flex flex-wrap justify-center gap-3">
            <Link to={marketplacePath} className="mm-btn-primary">
              <ArrowLeft className="h-4 w-4" />
              <span>{t.cropDetail.backToMarketplace}</span>
            </Link>
            <button type="button" onClick={() => void loadDetail()} className="mm-btn-secondary">
              <RefreshCw className="h-4 w-4" />
              <span>{t.common.retry}</span>
            </button>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left Column: Image Gallery + Description */}
          <div className="space-y-6 lg:col-span-7">
            <div className="mm-card overflow-hidden">
              <div className="relative">
                <CropImage
                  src={crop.image_urls[selectedImageIdx] ?? crop.image_urls[0]}
                  alt={`${crop.crop_name} ${crop.variety ?? ''}`}
                  cropName={crop.crop_name}
                  category={crop.category}
                  className="h-64 w-full sm:h-80"
                />
                <div className="absolute left-4 top-4 flex flex-wrap gap-2">
                  <span className="rounded-lg bg-forest-900/90 px-3 py-1 text-xs font-bold text-white">
                    {crop.category} • {t.cropDetail.gradeLabel} {crop.quality_grade.toUpperCase()}
                  </span>
                  <span
                    className={`rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(crop.status)}`}
                  >
                    {formatStatusLabel(crop.status, language)}
                  </span>
                  {crop.is_demo && <DemoDataBadge />}
                </div>
              </div>

              {crop.image_urls.length > 1 && (
                <div className="flex gap-2 overflow-x-auto border-t border-slate-100 bg-offwhite p-3">
                  {crop.image_urls.map((imgUrl, idx) => (
                    <button
                      key={`${imgUrl}-${idx}`}
                      type="button"
                      onClick={() => setSelectedImageIdx(idx)}
                      className={`overflow-hidden rounded-xl border-2 transition ${
                        idx === selectedImageIdx ? 'border-forest' : 'border-transparent opacity-75'
                      }`}
                    >
                      <CropImage
                        src={imgUrl}
                        alt={`${crop.crop_name} thumbnail ${idx + 1}`}
                        cropName={crop.crop_name}
                        category={crop.category}
                        showAttributionBadge={false}
                        className="h-14 w-20"
                      />
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="mm-card p-6">
              <h2 className="text-base font-bold text-forest-900">{t.cropDetail.descriptionTitle}</h2>
              <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-slate-700">
                {crop.description || t.cropDetail.noDescription}
              </p>

              <div className="mt-6 grid grid-cols-2 gap-4 rounded-2xl bg-offwhite p-4 text-xs sm:grid-cols-3">
                <div>
                  <p className="text-slate-500">{t.cropDetail.availableLot}</p>
                  <p className="mt-0.5 text-sm font-extrabold text-forest-900">
                    {Number(crop.quantity)} {crop.unit}
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">{t.cropDetail.initialLot}</p>
                  <p className="mt-0.5 text-sm font-bold text-slate-800">
                    {Number(crop.initial_quantity)} {crop.unit}
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">{t.cropDetail.harvestDate}</p>
                  <p className="mt-0.5 inline-flex items-center gap-1 text-sm font-semibold text-slate-800">
                    <Calendar className="h-3.5 w-3.5 text-leaf-600" />
                    {crop.harvest_date}
                  </p>
                </div>
                {crop.available_until && (
                  <div>
                    <p className="text-slate-500">{t.cropDetail.availableUntil}</p>
                    <p className="mt-0.5 text-sm font-semibold text-slate-800">
                      {crop.available_until}
                    </p>
                  </div>
                )}
                <div>
                  <p className="text-slate-500">{t.cropDetail.listedDate}</p>
                  <p className="mt-0.5 text-sm font-semibold text-slate-800">
                    {new Date(crop.created_at).toLocaleDateString('en-IN')}
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">{t.cropDetail.locationLabel}</p>
                  <p className="mt-0.5 text-sm font-semibold text-slate-800">
                    {crop.district}, {crop.state}
                  </p>
                </div>
              </div>
            </div>
          </div>

          {/* Right Column: Pricing + Farmer Public Card + Benchmark */}
          <div className="space-y-6 lg:col-span-5">
            <div className="mm-card p-6">
              <p className="text-xs font-bold uppercase tracking-wide text-slate-500">
                {t.cropDetail.askingRate}
              </p>
              <p className="mt-1 text-3xl font-extrabold text-forest">
                {formatINR(Number(crop.min_price_per_unit), language)}
                <span className="text-base font-semibold text-slate-500"> / {crop.unit}</span>
              </p>
              <p className="mt-2 text-xs text-slate-600">
                {t.cropDetail.availableLot}:{' '}
                <strong className="text-forest-900">
                  {Number(crop.quantity)} {crop.unit}
                </strong>
              </p>

              {role === 'buyer' && (
                <div className="mt-5 space-y-4 border-t border-slate-100 pt-5">
                  <div>
                    <h3 className="flex items-center gap-2 text-sm font-extrabold text-forest-900">
                      <Gavel className="h-4 w-4 text-gold-600" />
                      <span>{t.bidding.placeBidTitle}</span>
                    </h3>
                    <p className="mt-0.5 text-xs text-slate-500">
                      {t.cropDetail.askingRate}: {formatINR(Number(crop.min_price_per_unit), language)}/
                      {crop.unit} • {t.cropDetail.availableLot}: {Number(crop.quantity)} {crop.unit}
                    </p>
                  </div>

                  {submittedBid && (
                    <div className="rounded-xl border border-leaf-300 bg-leaf-50 p-3.5 text-xs">
                      <p className="font-extrabold text-forest-900">
                        {t.bidding.bidSubmittedTitle}
                      </p>
                      <p className="mt-1 text-slate-700">{t.bidding.bidSubmittedDesc}</p>
                      <div className="mt-3 flex flex-wrap gap-2">
                        <Link
                          to={getBuyerBidDetailPath(submittedBid.id)}
                          className="mm-btn-primary px-3 py-1.5 text-xs"
                        >
                          {t.bidding.viewThisNegotiation}
                        </Link>
                        <Link
                          to={ROUTES.BUYER.BIDS}
                          className="mm-btn-secondary px-3 py-1.5 text-xs"
                        >
                          {t.bidding.goToMyBids}
                        </Link>
                      </div>
                    </div>
                  )}

                  <form onSubmit={(e) => void handlePlaceBid(e)} className="space-y-3">
                    {bidFormError && (
                      <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-semibold text-red-700">
                        {bidFormError}
                      </div>
                    )}

                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <div>
                        <label
                          htmlFor="bid-price"
                          className="mb-1 block text-xs font-semibold text-slate-700"
                        >
                          {t.bidding.offeredPriceLabel}
                        </label>
                        <input
                          id="bid-price"
                          type="number"
                          min="0.01"
                          step="0.01"
                          required
                          value={offeredPrice}
                          onChange={(e) => setOfferedPrice(e.target.value)}
                          className="mm-input"
                        />
                      </div>

                      <div>
                        <label
                          htmlFor="bid-quantity"
                          className="mb-1 block text-xs font-semibold text-slate-700"
                        >
                          {t.bidding.requestedQtyLabel} ({crop.unit})
                        </label>
                        <input
                          id="bid-quantity"
                          type="number"
                          min="0.001"
                          max={Number(crop.quantity)}
                          step="0.001"
                          required
                          value={requestedQty}
                          onChange={(e) => setRequestedQty(e.target.value)}
                          className="mm-input"
                        />
                      </div>
                    </div>

                    <div>
                      <label
                        htmlFor="bid-message"
                        className="mb-1 block text-xs font-semibold text-slate-700"
                      >
                        {t.bidding.messageLabel}
                      </label>
                      <textarea
                        id="bid-message"
                        rows={2}
                        maxLength={1000}
                        value={bidMessage}
                        onChange={(e) => setBidMessage(e.target.value)}
                        placeholder={t.bidding.messagePlaceholder}
                        className="mm-input min-h-[70px] py-2"
                      />
                    </div>

                    <div className="flex items-center justify-between rounded-xl bg-offwhite px-3.5 py-2.5 text-xs">
                      <span className="font-semibold text-slate-600">
                        {t.bidding.totalOfferPreview}:
                      </span>
                      <span className="text-sm font-extrabold text-forest">
                        {Number(offeredPrice) > 0 && Number(requestedQty) > 0
                          ? formatINR(Number(offeredPrice) * Number(requestedQty), language)
                          : '₹0'}
                      </span>
                    </div>

                    <div>
                      <button
                        type="submit"
                        disabled={submittingBid}
                        className="mm-btn-gold w-full disabled:opacity-60"
                      >
                        {submittingBid ? (
                          <Loader2 className="h-4 w-4 animate-spin" />
                        ) : (
                          <Gavel className="h-4 w-4" />
                        )}
                        <span>
                          {submittingBid ? t.bidding.submittingBid : t.bidding.submitBid}
                        </span>
                      </button>
                    </div>
                  </form>
                </div>
              )}
            </div>

            {/* Public Non-PII Farmer Card */}
            <div className="mm-card p-6">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <UserCheck className="h-5 w-5 text-forest" />
                  <h2 className="text-base font-bold text-forest-900">
                    {t.cropDetail.farmerCardTitle}
                  </h2>
                </div>
                <span
                  className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(crop.farmer.verification_status)}`}
                >
                  {crop.farmer.verification_status === 'verified' ? (
                    <CheckCircle2 className="h-3.5 w-3.5" />
                  ) : (
                    <ShieldCheck className="h-3.5 w-3.5" />
                  )}
                  <span>{formatStatusLabel(crop.farmer.verification_status, language)}</span>
                </span>
              </div>

              <div className="mt-4 space-y-3 rounded-2xl bg-offwhite p-4 text-xs">
                <div>
                  <p className="text-slate-500">{crop.farmer.display_name}</p>
                  <p className="mt-0.5 inline-flex items-center gap-1 font-semibold text-forest-900">
                    <MapPin className="h-3.5 w-3.5 text-leaf-600" />
                    {[crop.farmer.village_or_city, crop.farmer.district, crop.farmer.state]
                      .filter(Boolean)
                      .join(', ')}
                  </p>
                </div>

                <div className="grid grid-cols-2 gap-3 border-t border-forest-100 pt-3">
                  <div>
                    <p className="text-slate-500">{t.cropDetail.farmOrFpo}</p>
                    <p className="mt-0.5 font-bold text-slate-800">
                      {crop.farmer.farm_name || t.cropDetail.independentFarmer}
                    </p>
                  </div>
                  {crop.farmer.farm_size_acres !== null && (
                    <div>
                      <p className="text-slate-500">{t.cropDetail.farmSize}</p>
                      <p className="mt-0.5 font-bold text-slate-800">
                        {crop.farmer.farm_size_acres} Acres
                      </p>
                    </div>
                  )}
                </div>

                {crop.farmer.primary_crops.length > 0 && (
                  <div className="border-t border-forest-100 pt-3">
                    <p className="text-slate-500">{t.cropDetail.primaryCrops}</p>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {crop.farmer.primary_crops.map((pc) => (
                        <span
                          key={pc}
                          className="rounded-lg border border-forest-200 bg-white px-2.5 py-0.5 text-[11px] font-semibold text-forest"
                        >
                          {pc}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* Real Mandi Price Benchmark & Provenance (honest unavailable state when absent) */}
            {crop.mandi_benchmark ? (
              <div className="mm-card p-6">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <TrendingUp className="h-5 w-5 text-leaf-600" />
                    <h2 className="text-base font-bold text-forest-900">
                      {t.cropDetail.benchmarkTitle}
                    </h2>
                  </div>
                  <FreshnessBadge
                    status={crop.mandi_benchmark.freshness_status}
                    ageDays={crop.mandi_benchmark.age_days}
                  />
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  {crop.mandi_benchmark.mandi_name} ({crop.mandi_benchmark.district},{' '}
                  {crop.mandi_benchmark.state})
                </p>

                {crop.mandi_benchmark.freshness_status === 'STALE' && (
                  <p className="mt-3 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-900">
                    {t.mandi.staleWarning}
                  </p>
                )}

                <div className="mt-4 grid grid-cols-2 gap-3 rounded-xl bg-offwhite p-4 text-xs">
                  <div>
                    <p className="text-slate-500">{t.cropDetail.modalPrice}</p>
                    <p className="mt-0.5 text-base font-extrabold text-forest">
                      {formatINR(Number(crop.mandi_benchmark.modal_price), language)}/
                      {crop.mandi_benchmark.unit}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-500">{t.cropDetail.rangePrice}</p>
                    <p className="mt-0.5 font-bold text-slate-800">
                      {formatINR(Number(crop.mandi_benchmark.min_price), language)} –{' '}
                      {formatINR(Number(crop.mandi_benchmark.max_price), language)}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-500">
                      {t.cropDetail.recordedOn}: {crop.mandi_benchmark.recorded_date}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-500">
                      {t.mandi.sourceLabel}: {crop.mandi_benchmark.source}
                    </p>
                  </div>
                </div>
              </div>
            ) : (
              <div className="mm-card border-dashed border-forest-200 bg-offwhite/60 p-5 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-sm font-bold text-forest-900">
                    {t.mandi.benchmarkUnavailableTitle}
                  </h2>
                  <FreshnessBadge status="UNAVAILABLE" />
                </div>
                <p className="mt-1.5 text-slate-600">{t.mandi.benchmarkUnavailableDesc}</p>
              </div>
            )}
          </div>
        </div>
      )}
    </DashboardLayout>
  );
};
