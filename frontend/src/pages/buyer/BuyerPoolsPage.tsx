import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  Clock,
  Gavel,
  MapPin,
  RefreshCw,
  Scale,
  ShoppingBag,
  Users,
} from 'lucide-react';
import { ApiError } from '../../api/client';
import {
  getPoolDetail,
  GroupPoolDetail,
  GroupPoolSummary,
  listPools,
  placePoolBid,
  PoolSortBy,
  updatePoolBid,
  withdrawPoolBid,
} from '../../api/pools';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { DemoDataBadge } from '../../components/ui/DemoDataBadge';
import { EmptyState } from '../../components/ui/EmptyState';
import { LiveSyncPill } from '../../components/ui/LiveSyncPill';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { Modal } from '../../components/ui/Modal';
import { PageHeader } from '../../components/ui/PageHeader';
import { SearchBar } from '../../components/ui/SearchBar';
import { StatCard } from '../../components/ui/StatCard';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { useLivePolling } from '../../hooks/useLivePolling';
import { getBuyerOrderDetailPath } from '../../routes/routeConfig';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

export const BuyerPoolsPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();

  const [pools, setPools] = useState<GroupPoolSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);

  const [search, setSearch] = useState('');
  const [openForBids, setOpenForBids] = useState(true);
  const [sortBy, setSortBy] = useState<PoolSortBy>('newest');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedPool, setSelectedPool] = useState<GroupPoolDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const [bidPrice, setBidPrice] = useState('');
  const [bidQty, setBidQty] = useState('');
  const [bidMsg, setBidMsg] = useState('');
  const [editingBidId, setEditingBidId] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const loadPools = useCallback(async (silent = false) => {
    if (!silent) {
      setLoading(true);
      setError(null);
    }
    try {
      const res = await listPools({
        search: search || undefined,
        open_for_bids: openForBids,
        sort_by: sortBy,
        page,
        page_size: 9,
      });
      setPools(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      if (!silent) {
        setError(err instanceof ApiError ? err.message : 'Unable to load collective crop pools.');
      }
    } finally {
      if (!silent) {
        setLoading(false);
      }
    }
  }, [openForBids, page, search, sortBy]);

  const { lastUpdatedAt, isSyncing, markSynced } = useLivePolling(
    () => loadPools(true),
    { intervalMs: 20000, enabled: !selectedPool }
  );

  useEffect(() => {
    void loadPools(false).then(() => markSynced());
  }, [loadPools, markSynced]);

  const openModal = async (poolId: string) => {
    setLoadingDetail(true);
    setEditingBidId(null);
    try {
      const detail = await getPoolDetail(poolId);
      setSelectedPool(detail);
      setBidPrice(detail.target_price_per_unit);
      setBidQty(detail.available_for_order);
      setBidMsg('');
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Unable to load pool details',
        description: err instanceof ApiError ? err.message : 'Please try again.',
      });
    } finally {
      setLoadingDetail(false);
    }
  };

  const handleSubmitBid = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPool || submitting) return;
    const price = Number(bidPrice);
    const qty = Number(bidQty);
    if (!Number.isFinite(price) || price <= 0 || !Number.isFinite(qty) || qty <= 0) {
      showToast({ type: 'error', title: 'Enter valid positive bid price and quantity' });
      return;
    }

    setSubmitting(true);
    try {
      const updated = editingBidId
        ? await updatePoolBid(selectedPool.id, editingBidId, {
            offered_price_per_unit: price,
            quantity_requested: qty,
            message: bidMsg.trim() || undefined,
          })
        : await placePoolBid(selectedPool.id, {
            offered_price_per_unit: price,
            quantity_requested: qty,
            message: bidMsg.trim() || undefined,
          });
      setSelectedPool(updated);
      setEditingBidId(null);
      setBidMsg('');
      showToast({
        type: 'success',
        title: editingBidId ? 'Collective bid updated' : 'Collective bid submitted',
        description: `Offer of ${formatINR(price)}/${updated.unit} for ${qty} ${updated.unit} recorded.`,
      });
      await loadPools();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Bid submission failed',
        description: err instanceof ApiError ? err.message : 'Please verify quantity and status.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleWithdrawBid = async (bidId: string) => {
    if (!selectedPool || submitting) return;
    setSubmitting(true);
    try {
      const updated = await withdrawPoolBid(selectedPool.id, bidId);
      setSelectedPool(updated);
      showToast({ type: 'success', title: 'Bid withdrawn cleanly' });
      await loadPools();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Could not withdraw bid',
        description: err instanceof ApiError ? err.message : 'Please try again.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const totalPooledLotsCount = useMemo(
    () => pools.reduce((acc, p) => acc + p.member_count, 0),
    [pools]
  );

  const activeOwnBid = useMemo(
    () =>
      selectedPool?.bids.find(
        (b) => b.is_own_bid && (b.status === 'pending' || b.status === 'countered')
      ) ?? null,
    [selectedPool]
  );

  const canBidOnSelected = Boolean(
    selectedPool &&
      selectedPool.moderation_status === 'clear' &&
      ['target_reached', 'locked', 'bidding'].includes(selectedPool.status) &&
      Number(selectedPool.available_for_order) > 0
  );

  return (
    <DashboardLayout role="buyer">
      <PageHeader
        title={t.pools.buyerTitle}
        subtitle={t.pools.buyerSubtitle}
        actions={<LiveSyncPill lastUpdatedAt={lastUpdatedAt} isSyncing={isSyncing} />}
      />

      <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard
          label="Discoverable Pools"
          value={total}
          helperText={openForBids ? 'Open & ready for bulk buyer bids' : 'All active regional collectives'}
          icon={<Users className="h-5 w-5" />}
          accent="forest"
          isDemo={false}
        />
        <StatCard
          label="Contributing Farmers (Shown)"
          value={totalPooledLotsCount}
          helperText="Verified individual growers in shown lots"
          icon={<Scale className="h-5 w-5" />}
          accent="leaf"
          isDemo={false}
        />
        <StatCard
          label="Collective Dispatch Standard"
          value={pools.filter((p) => Number(p.available_for_order) > 0).length}
          helperText="Multi-origin farm dispatch coordination"
          icon={<Gavel className="h-5 w-5" />}
          accent="gold"
          isDemo={false}
        />
      </div>

      {/* Filters */}
      <div className="mb-6 grid grid-cols-1 items-center gap-3 md:grid-cols-12">
        <div className="md:col-span-5">
          <SearchBar
            value={search}
            onChange={(val) => {
              setSearch(val);
              setPage(1);
            }}
            placeholder={t.pools.searchPlaceholder}
          />
        </div>
        <div className="md:col-span-4">
          <label className="flex min-h-[42px] cursor-pointer items-center gap-2 rounded-xl border border-forest-100 bg-white px-3.5 py-2 text-xs font-bold text-slate-700">
            <input
              type="checkbox"
              checked={openForBids}
              onChange={(e) => {
                setOpenForBids(e.target.checked);
                setPage(1);
              }}
              className="h-4 w-4 accent-forest"
            />
            <span>{t.pools.openForBidsOnly}</span>
          </label>
        </div>
        <div className="md:col-span-3">
          <select
            aria-label="Sort buyer pools"
            value={sortBy}
            onChange={(e) => {
              setSortBy(e.target.value as PoolSortBy);
              setPage(1);
            }}
            className="mm-input text-xs"
          >
            <option value="newest">Newest Pools</option>
            <option value="fill_desc">Highest Pooled Volume</option>
            <option value="price_asc">Lowest Target Price</option>
            <option value="deadline_asc">Nearest Deadline</option>
          </select>
        </div>
      </div>

      {loading ? (
        <LoadingSpinner label={t.common.loadingData} />
      ) : error ? (
        <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
          <AlertCircle className="h-8 w-8 text-red-600" />
          <p className="mt-3 text-sm font-bold text-slate-900">{error}</p>
          <button type="button" onClick={() => void loadPools()} className="mm-btn-primary mt-4 text-xs">
            <RefreshCw className="h-4 w-4" />
            <span>{t.pools.retry}</span>
          </button>
        </div>
      ) : pools.length === 0 ? (
        <EmptyState
          icon={<Users className="h-7 w-7" />}
          title={t.pools.emptyDiscoverTitle}
          description="No collective pools match your filters right now. Toggle off 'Open for Buyer Bids Only' to view pools currently filling."
        />
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
            {pools.map((pool) => {
              const fillPct = Math.min(100, Math.max(0, Number(pool.fill_percentage)));
              return (
                <div key={pool.id} className="mm-card flex flex-col justify-between p-5">
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`inline-flex rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(
                          pool.status
                        )}`}
                      >
                        {formatStatusLabel(pool.status)}
                      </span>
                      {pool.is_demo && <DemoDataBadge />}
                    </div>
                    <h3 className="mt-3 text-base font-extrabold text-forest-900">{pool.title}</h3>
                    <p className="mt-1 text-xs font-semibold text-slate-600">
                      {pool.crop_name}
                      {pool.variety ? ` (${pool.variety})` : ''} • Grade {pool.quality_grade}
                    </p>
                    <p className="mt-1 flex items-center gap-1 text-xs text-slate-500">
                      <MapPin className="h-3.5 w-3.5 text-leaf-600" />
                      {pool.district}, {pool.state}
                    </p>

                    <div className="mt-4">
                      <div className="flex items-center justify-between text-xs font-bold">
                        <span className="text-slate-700">
                          Pooled: {pool.current_quantity} {pool.unit}
                        </span>
                        <span className="text-forest">{fillPct.toFixed(0)}%</span>
                      </div>
                      <div className="mt-1.5 h-2.5 w-full overflow-hidden rounded-full bg-forest-100">
                        <div className="h-full rounded-full bg-leaf" style={{ width: `${fillPct}%` }} />
                      </div>
                    </div>

                    <div className="mt-4 grid grid-cols-3 gap-2 rounded-xl bg-offwhite p-2.5 text-center text-xs">
                      <div>
                        <p className="text-[10px] text-slate-500">Target Ask</p>
                        <p className="font-extrabold text-forest">
                          {formatINR(Number(pool.target_price_per_unit))}/{pool.unit}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] text-slate-500">Available</p>
                        <p className="font-extrabold text-slate-800">
                          {pool.available_for_order} {pool.unit}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] text-slate-500">Farmers</p>
                        <p className="font-extrabold text-slate-800">{pool.member_count}</p>
                      </div>
                    </div>
                  </div>

                  <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
                    <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
                      <Clock className="h-3.5 w-3.5" />
                      {new Date(pool.deadline_at).toLocaleDateString()}
                    </span>
                    <button
                      type="button"
                      onClick={() => void openModal(pool.id)}
                      className="mm-btn-gold min-h-[36px] px-3 py-1.5 text-xs"
                    >
                      Inspect & Bid
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          {totalPages > 1 && (
            <div className="flex items-center justify-center gap-3 pt-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="mm-btn-secondary min-h-[38px] px-3 py-1.5 text-xs disabled:opacity-50"
              >
                {t.admin.previous}
              </button>
              <span className="text-xs font-bold text-slate-700">
                {t.admin.pageOf} {page} / {totalPages}
              </span>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="mm-btn-secondary min-h-[38px] px-3 py-1.5 text-xs disabled:opacity-50"
              >
                {t.admin.next}
              </button>
            </div>
          )}
        </div>
      )}

      {/* Buyer Pool Detail & Bidding Modal */}
      <Modal
        isOpen={Boolean(selectedPool) || loadingDetail}
        onClose={() => setSelectedPool(null)}
        title={selectedPool ? selectedPool.title : 'Loading collective pool...'}
        subtitle={
          selectedPool
            ? `${selectedPool.crop_name}${selectedPool.variety ? ` (${selectedPool.variety})` : ''} • Grade ${
                selectedPool.quality_grade
              } • Organizer: ${selectedPool.creator_name}`
            : undefined
        }
        maxWidthClass="max-w-3xl"
      >
        {loadingDetail || !selectedPool ? (
          <LoadingSpinner label={t.common.loadingData} />
        ) : (
          <div className="space-y-5 text-xs">
            <div className="rounded-2xl border border-forest-100 bg-offwhite p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span
                  className={`inline-flex rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(
                    selectedPool.status
                  )}`}
                >
                  {formatStatusLabel(selectedPool.status)}
                </span>
                <span className="font-bold text-forest">
                  Target Ask: {formatINR(Number(selectedPool.target_price_per_unit))}/{selectedPool.unit}
                </span>
              </div>
              <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3">
                <div>
                  <p className="text-[11px] text-slate-500">Available Pooled Stock</p>
                  <p className="font-extrabold text-forest-900">
                    {selectedPool.available_for_order} {selectedPool.unit}
                  </p>
                </div>
                <div>
                  <p className="text-[11px] text-slate-500">Origin Regions</p>
                  <p className="font-bold text-slate-800">
                    {selectedPool.multi_origin_districts.length > 0
                      ? selectedPool.multi_origin_districts.join(' • ')
                      : `${selectedPool.district}, ${selectedPool.state}`}
                  </p>
                </div>
                <div>
                  <p className="text-[11px] text-slate-500">Contributors</p>
                  <p className="font-extrabold text-slate-800">{selectedPool.member_count} farmers</p>
                </div>
              </div>
              {selectedPool.multi_origin_districts.length > 1 && (
                <p className="mt-3 rounded-xl bg-gold-50 px-3 py-2 text-[11px] font-semibold text-gold-900">
                  {t.pools.multiOriginNotice}
                </p>
              )}
            </div>

            {/* Public Contributing Farmer Breakdown (No PII) */}
            <div>
              <h4 className="mb-2 text-sm font-extrabold text-forest-900">
                Contributing Farm Lots ({selectedPool.members.length})
              </h4>
              <div className="overflow-x-auto rounded-2xl border border-forest-100 bg-white">
                <table className="min-w-full divide-y divide-forest-100 text-left">
                  <thead className="bg-offwhite text-[11px] font-bold uppercase text-slate-500">
                    <tr>
                      <th className="px-3 py-2">Farmer</th>
                      <th className="px-3 py-2">Origin District</th>
                      <th className="px-3 py-2">Quantity</th>
                      <th className="px-3 py-2">Share</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {selectedPool.members.map((m) => (
                      <tr key={m.id}>
                        <td className="px-3 py-2 font-bold text-forest-900">{m.farmer_display_name}</td>
                        <td className="px-3 py-2 text-slate-600">
                          {m.district}, {m.state}
                        </td>
                        <td className="px-3 py-2 font-bold">
                          {m.contributed_quantity} {selectedPool.unit}
                        </td>
                        <td className="px-3 py-2">{m.share_percentage}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Buyer's Own Bids */}
            {selectedPool.bids.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-sm font-extrabold text-forest-900">Your Collective Bids</h4>
                {selectedPool.bids.map((b) => (
                  <div
                    key={b.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-forest-100 bg-white p-3.5"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-extrabold text-forest">
                          ₹{b.offered_price_per_unit}/{selectedPool.unit} × {b.quantity_requested}{' '}
                          {selectedPool.unit} ({formatINR(Number(b.total_amount))})
                        </span>
                        <span
                          className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-bold ${getStatusBadgeStyle(
                            b.status
                          )}`}
                        >
                          {formatStatusLabel(b.status)}
                        </span>
                      </div>
                      {b.message && <p className="mt-1 text-slate-600">{b.message}</p>}
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {['pending', 'countered'].includes(b.status) && (
                        <>
                          <button
                            type="button"
                            onClick={() => {
                              setEditingBidId(b.id);
                              setBidPrice(b.offered_price_per_unit);
                              setBidQty(b.quantity_requested);
                              setBidMsg(b.message ?? '');
                            }}
                            className="mm-btn-secondary min-h-[34px] px-2.5 py-1 text-xs"
                          >
                            Edit Bid
                          </button>
                          <button
                            type="button"
                            disabled={submitting}
                            onClick={() => void handleWithdrawBid(b.id)}
                            className="rounded-xl border border-red-200 bg-red-50 px-2.5 py-1 font-bold text-red-700 hover:bg-red-100"
                          >
                            {t.pools.withdrawBidBtn}
                          </button>
                        </>
                      )}
                      {b.order_id && (
                        <Link
                          to={getBuyerOrderDetailPath(b.order_id)}
                          className="mm-btn-primary min-h-[34px] px-3 py-1 text-xs"
                        >
                          <ShoppingBag className="h-3.5 w-3.5" />
                          <span>Open Order {b.order_number}</span>
                        </Link>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Place or Update Bid Form */}
            {canBidOnSelected && (!activeOwnBid || editingBidId) && (
              <form
                onSubmit={(e) => void handleSubmitBid(e)}
                className="space-y-3 rounded-2xl border border-gold-300 bg-gold-50/40 p-4"
              >
                <h4 className="text-sm font-extrabold text-forest-900">
                  {editingBidId ? t.pools.updateBidBtn : t.pools.placeBidBtn}
                </h4>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block font-bold text-slate-700">
                      Offered Price per {selectedPool.unit} (INR) *
                    </label>
                    <input
                      type="number"
                      required
                      min="1"
                      step="0.01"
                      value={bidPrice}
                      onChange={(e) => setBidPrice(e.target.value)}
                      className="mm-input bg-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-bold text-slate-700">
                      Quantity Requested ({selectedPool.unit}) *
                    </label>
                    <input
                      type="number"
                      required
                      min="0.001"
                      step="0.001"
                      max={Number(selectedPool.available_for_order)}
                      value={bidQty}
                      onChange={(e) => setBidQty(e.target.value)}
                      className="mm-input bg-white"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="mb-1 block font-bold text-slate-700">Terms / Note (Optional)</label>
                    <input
                      type="text"
                      placeholder="e.g., Immediate dispatch pickup or APMC unloading terms"
                      value={bidMsg}
                      onChange={(e) => setBidMsg(e.target.value)}
                      className="mm-input bg-white"
                    />
                  </div>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-forest-900">
                    Total Offer: {formatINR((Number(bidPrice) || 0) * (Number(bidQty) || 0))}
                  </span>
                  <div className="flex gap-2">
                    {editingBidId && (
                      <button
                        type="button"
                        onClick={() => setEditingBidId(null)}
                        className="mm-btn-secondary min-h-[36px] px-3 py-1 text-xs"
                      >
                        Cancel
                      </button>
                    )}
                    <button
                      type="submit"
                      disabled={submitting}
                      className="mm-btn-gold min-h-[38px] px-4 py-1.5 text-xs disabled:opacity-60"
                    >
                      {submitting ? 'Submitting...' : editingBidId ? t.pools.updateBidBtn : t.pools.placeBidBtn}
                    </button>
                  </div>
                </div>
              </form>
            )}

            {!canBidOnSelected && (
              <p className="rounded-xl bg-slate-50 p-3 text-slate-600">
                This pool is currently in status <strong>{formatStatusLabel(selectedPool.status)}</strong> and is not accepting new bids.
              </p>
            )}
          </div>
        )}
      </Modal>
    </DashboardLayout>
  );
};
