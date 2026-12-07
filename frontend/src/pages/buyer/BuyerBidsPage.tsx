import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertCircle, Gavel, RefreshCw, Store } from 'lucide-react';
import { BidSummary, getMyBuyerBids } from '../../api/bids';
import { ApiError } from '../../api/client';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { CropImage } from '../../components/ui/CropImage';
import { EmptyState } from '../../components/ui/EmptyState';
import { FilterPanel } from '../../components/ui/FilterPanel';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { PageHeader } from '../../components/ui/PageHeader';
import { SearchBar } from '../../components/ui/SearchBar';
import { useLanguage } from '../../context/LanguageContext';
import { getBuyerBidDetailPath, getBuyerOrderDetailPath, ROUTES } from '../../routes/routeConfig';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

export const BuyerBidsPage: React.FC = () => {
  const { t } = useLanguage();

  const [bids, setBids] = useState<BidSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadBids = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getMyBuyerBids({
        status: statusFilter !== 'all' ? statusFilter : undefined,
        search: search.trim() || undefined,
        page,
        page_size: 12,
      });
      setBids(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to fetch your bids.');
    } finally {
      setLoading(false);
    }
  }, [statusFilter, search, page]);

  useEffect(() => {
    void loadBids();
  }, [loadBids]);

  return (
    <DashboardLayout role="buyer">
      <PageHeader
        title={t.bidding.myBidsTitle}
        subtitle={t.bidding.myBidsSubtitle}
        actions={
          <Link to={ROUTES.BUYER.MARKETPLACE} className="mm-btn-primary">
            <Store className="h-4 w-4" />
            <span>{t.buyerDashboard.browseMarketplace}</span>
          </Link>
        }
      />

      <div className="space-y-4">
        <SearchBar
          value={search}
          onChange={(val) => {
            setSearch(val);
            setPage(1);
          }}
          placeholder={t.bidding.searchBuyerPlaceholder}
        />

        <FilterPanel
          resultCount={total}
          onReset={() => {
            setSearch('');
            setStatusFilter('all');
            setPage(1);
          }}
          fields={[
            {
              key: 'status',
              label: 'Status',
              value: statusFilter,
              onChange: (val) => {
                setStatusFilter(val);
                setPage(1);
              },
              options: [
                { label: t.bidding.statusAll, value: 'all' },
                { label: t.bidding.statusPending, value: 'pending' },
                { label: t.bidding.statusCountered, value: 'countered' },
                { label: t.bidding.statusAccepted, value: 'accepted' },
                { label: t.bidding.statusRejected, value: 'rejected' },
                { label: t.bidding.statusWithdrawn, value: 'withdrawn' },
                { label: t.bidding.statusExpired, value: 'expired' },
              ],
            },
          ]}
        />

        {loading ? (
          <LoadingSpinner label={t.common.loadingData} />
        ) : error ? (
          <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
            <AlertCircle className="h-8 w-8 text-red-600" />
            <p className="mt-3 text-sm font-bold text-slate-900">{error}</p>
            <button type="button" onClick={() => void loadBids()} className="mm-btn-primary mt-4">
              <RefreshCw className="h-4 w-4" />
              <span>{t.common.retry}</span>
            </button>
          </div>
        ) : bids.length === 0 ? (
          <EmptyState
            title={t.bidding.emptyBuyerTitle}
            description={t.bidding.emptyBuyerDesc}
            action={
              <Link to={ROUTES.BUYER.MARKETPLACE} className="mm-btn-primary">
                <Store className="h-4 w-4" />
                <span>{t.buyerDashboard.browseMarketplace}</span>
              </Link>
            }
          />
        ) : (
          <>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
              {bids.map((bid) => (
                <div
                  key={bid.id}
                  className="mm-card flex flex-col justify-between overflow-hidden transition hover:shadow-elevated"
                >
                  <div>
                    <div className="relative">
                      <CropImage
                        src={bid.crop.image_urls[0]}
                        alt={bid.crop.crop_name}
                        category={bid.crop.category}
                        className="h-36 w-full"
                      />
                      <span
                        className={`absolute right-3 top-3 inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(bid.status)}`}
                      >
                        {formatStatusLabel(bid.status)}
                      </span>
                    </div>

                    <div className="p-4">
                      <h2 className="text-base font-extrabold text-forest-900">
                        {bid.crop.crop_name}
                        {bid.crop.variety ? ` (${bid.crop.variety})` : ''}
                      </h2>
                      <p className="mt-0.5 text-xs text-slate-600">
                        {bid.farmer.display_name} • {bid.crop.district}, {bid.crop.state}
                      </p>

                      {bid.order_id && bid.order_number ? (
                        <Link
                          to={getBuyerOrderDetailPath(bid.order_id)}
                          className="mt-2 inline-flex rounded-lg bg-emerald-50 px-2.5 py-1 text-[11px] font-bold text-emerald-800 hover:underline"
                        >
                          {t.orders.convertedOrderBadge}: {bid.order_number} →
                        </Link>
                      ) : bid.awaiting_order_processing ? (
                        <p className="mt-2 rounded-lg bg-leaf-50 px-2.5 py-1 text-[11px] font-bold text-forest-800">
                          {t.bidding.awaitingOrderBadge}
                        </p>
                      ) : null}

                      <div className="mt-3 grid grid-cols-2 gap-2 rounded-xl bg-offwhite p-3 text-xs">
                        <div>
                          <p className="text-slate-500">{t.bidding.currentOfferLabel}</p>
                          <p className="font-extrabold text-forest">
                            {formatINR(Number(bid.offered_price_per_unit))}/{bid.crop.unit}
                          </p>
                        </div>
                        <div>
                          <p className="text-slate-500">{t.bidding.requestedQtyLabel}</p>
                          <p className="font-bold text-slate-800">
                            {Number(bid.quantity_requested)} {bid.crop.unit}
                          </p>
                        </div>
                        <div>
                          <p className="text-slate-500">Total</p>
                          <p className="font-bold text-forest-900">
                            {formatINR(Number(bid.total_amount))}
                          </p>
                        </div>
                        <div>
                          <p className="text-slate-500">Updated</p>
                          <p className="font-semibold text-slate-700">
                            {new Date(bid.updated_at).toLocaleDateString('en-IN')}
                          </p>
                        </div>
                      </div>
                    </div>
                  </div>

                  <div className="border-t border-slate-100 bg-offwhite/60 px-4 py-3">
                    <Link
                      to={getBuyerBidDetailPath(bid.id)}
                      className="mm-btn-primary w-full text-xs"
                    >
                      <Gavel className="h-3.5 w-3.5" />
                      <span>{t.bidding.viewNegotiation}</span>
                    </Link>
                  </div>
                </div>
              ))}
            </div>

            {totalPages > 1 && (
              <div className="flex items-center justify-between rounded-2xl border border-forest-100 bg-white px-4 py-3 text-xs font-semibold text-slate-600">
                <span>
                  {t.marketplace.pageOf} {page} {t.marketplace.of} {totalPages} ({total})
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="rounded-xl border border-forest-200 px-3 py-1.5 font-bold text-forest disabled:opacity-40"
                  >
                    {t.marketplace.previous}
                  </button>
                  <button
                    type="button"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    className="rounded-xl border border-forest-200 px-3 py-1.5 font-bold text-forest disabled:opacity-40"
                  >
                    {t.marketplace.next}
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </DashboardLayout>
  );
};
