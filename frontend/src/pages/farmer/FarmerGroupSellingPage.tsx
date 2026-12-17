import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Gavel,
  Lock,
  PackageCheck,
  PlusCircle,
  RefreshCw,
  Scale,
  ShieldAlert,
  ShoppingBag,
  Sprout,
  Users,
  XCircle,
} from 'lucide-react';
import { ApiError } from '../../api/client';
import { CropListing, getMyCrops } from '../../api/crops';
import {
  acceptPoolBid,
  cancelPool,
  completePool,
  createPool,
  getPoolDetail,
  GroupOrderAllocationItem,
  GroupPoolDetail,
  GroupPoolSummary,
  joinPool,
  listMyAllocations,
  listMyPools,
  listPools,
  lockPool,
  openPool,
  openPoolBidding,
  PoolSortBy,
  PoolStatus,
  PoolUnit,
  withdrawFromPool,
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
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { useLivePolling } from '../../hooks/useLivePolling';
import { getFarmerOrderDetailPath, ROUTES } from '../../routes/routeConfig';
import { CropQualityGrade } from '../../types';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

type ActiveTab = 'discover' | 'my' | 'allocations';

const CATEGORIES = ['Vegetables', 'Grains', 'Pulses', 'Oilseeds', 'Fruits', 'Spices', 'Other'];

function defaultDeadlineValue(): string {
  const dt = new Date(Date.now() + 7 * 24 * 60 * 60 * 1000);
  dt.setMinutes(dt.getMinutes() - dt.getTimezoneOffset());
  return dt.toISOString().slice(0, 16);
}

export const FarmerGroupSellingPage: React.FC = () => {
  const { user } = useAuth();
  const { t } = useLanguage();
  const { showToast } = useToast();

  const [activeTab, setActiveTab] = useState<ActiveTab>('discover');
  const [pools, setPools] = useState<GroupPoolSummary[]>([]);
  const [myPools, setMyPools] = useState<GroupPoolSummary[]>([]);
  const [allocations, setAllocations] = useState<GroupOrderAllocationItem[]>([]);
  const [myActiveCrops, setMyActiveCrops] = useState<CropListing[]>([]);

  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<PoolStatus | ''>('');
  const [sortBy, setSortBy] = useState<PoolSortBy>('newest');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Selected pool detail modal
  const [selectedPool, setSelectedPool] = useState<GroupPoolDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  // Join pool form state
  const [joinListingId, setJoinListingId] = useState('');
  const [joinQuantity, setJoinQuantity] = useState('');
  const [actionBusy, setActionBusy] = useState(false);

  // Withdraw confirmation state
  const [showWithdrawForm, setShowWithdrawForm] = useState(false);
  const [withdrawReason, setWithdrawReason] = useState('');

  // Accept bid form state
  const [acceptingBidId, setAcceptingBidId] = useState<string | null>(null);
  const [acceptDeliveryNotes, setAcceptDeliveryNotes] = useState('');

  // Create pool modal state
  const [createOpen, setCreateOpen] = useState(false);
  const [createForm, setCreateForm] = useState({
    title: '',
    description: '',
    crop_name: '',
    category: 'Vegetables',
    variety: '',
    quality_grade: 'A' as CropQualityGrade,
    target_quantity: '',
    unit: 'quintal' as PoolUnit,
    target_price_per_unit: '',
    state: user?.state ?? 'Maharashtra',
    district: user?.district ?? '',
    deadline_at: defaultDeadlineValue(),
    initial_status: 'open' as 'draft' | 'open',
    initial_listing_id: '',
    initial_contribution_quantity: '',
  });

  const loadData = useCallback(async (silent = false) => {
    if (!silent) {
      setLoading(true);
      setError(null);
    }
    try {
      const [cropsRes, allocsRes] = await Promise.all([
        getMyCrops({ status: 'active', page_size: 50 }).catch(() => ({ items: [] as CropListing[] })),
        listMyAllocations({ page_size: 50 }).catch(() => ({
          items: [] as GroupOrderAllocationItem[],
          total: 0,
          page: 1,
          page_size: 50,
          total_pages: 1,
        })),
      ]);
      setMyActiveCrops(cropsRes.items);
      setAllocations(allocsRes.items);

      if (activeTab === 'discover') {
        const res = await listPools({
          search: search || undefined,
          status: (statusFilter || undefined) as PoolStatus | undefined,
          sort_by: sortBy,
          page,
          page_size: 9,
        });
        setPools(res.items);
        setTotal(res.total);
        setTotalPages(res.total_pages);
      } else if (activeTab === 'my') {
        const res = await listMyPools({
          status: (statusFilter || undefined) as PoolStatus | undefined,
          page,
          page_size: 9,
        });
        setMyPools(res.items);
        setTotal(res.total);
        setTotalPages(res.total_pages);
      } else {
        setTotal(allocsRes.total);
        setTotalPages(allocsRes.total_pages);
      }
    } catch (err) {
      if (!silent) {
        setError(err instanceof ApiError ? err.message : 'Unable to load group selling pools.');
      }
    } finally {
      if (!silent) {
        setLoading(false);
      }
    }
  }, [activeTab, page, search, sortBy, statusFilter]);

  const { lastUpdatedAt, isSyncing, markSynced } = useLivePolling(
    () => loadData(true),
    { intervalMs: 20000, enabled: !selectedPool && !createOpen }
  );

  useEffect(() => {
    void loadData(false).then(() => markSynced());
  }, [loadData, markSynced]);

  const openDetailModal = async (poolId: string) => {
    setLoadingDetail(true);
    setShowWithdrawForm(false);
    setWithdrawReason('');
    setAcceptingBidId(null);
    setAcceptDeliveryNotes('');
    try {
      const detail = await getPoolDetail(poolId);
      setSelectedPool(detail);
      setJoinListingId('');
      setJoinQuantity('');
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Unable to open pool',
        description: err instanceof ApiError ? err.message : 'Please try again.',
      });
    } finally {
      setLoadingDetail(false);
    }
  };

  const refreshSelectedAndList = async (poolId: string) => {
    const detail = await getPoolDetail(poolId);
    setSelectedPool(detail);
    await loadData();
  };

  const matchingCropsForSelected = useMemo(() => {
    if (!selectedPool) return [];
    return myActiveCrops.filter((crop) => {
      const sameCrop = crop.crop_name.trim().toLowerCase() === selectedPool.crop_name.trim().toLowerCase();
      const sameUnit = crop.unit === selectedPool.unit;
      const sameGrade = crop.quality_grade === selectedPool.quality_grade;
      const sameVariety =
        !selectedPool.variety ||
        !crop.variety ||
        crop.variety.trim().toLowerCase() === selectedPool.variety.trim().toLowerCase();
      return sameCrop && sameUnit && sameGrade && sameVariety && Number(crop.quantity) > 0;
    });
  }, [myActiveCrops, selectedPool]);

  const handleCreatePool = async (e: React.FormEvent) => {
    e.preventDefault();
    if (actionBusy) return;
    const targetQty = Number(createForm.target_quantity);
    const targetPrice = Number(createForm.target_price_per_unit);
    if (!createForm.title.trim() || !createForm.crop_name.trim() || !createForm.state.trim() || !createForm.district.trim()) {
      showToast({ type: 'error', title: 'Complete required pool details' });
      return;
    }
    if (!Number.isFinite(targetQty) || targetQty <= 0 || !Number.isFinite(targetPrice) || targetPrice <= 0) {
      showToast({ type: 'error', title: 'Target quantity and price must be positive numbers' });
      return;
    }

    const initQty = createForm.initial_listing_id ? Number(createForm.initial_contribution_quantity) : null;
    if (createForm.initial_listing_id && (!initQty || initQty <= 0)) {
      showToast({ type: 'error', title: 'Enter your initial contribution quantity' });
      return;
    }

    setActionBusy(true);
    try {
      const created = await createPool({
        title: createForm.title.trim(),
        description: createForm.description.trim() || null,
        crop_name: createForm.crop_name.trim(),
        category: createForm.category,
        variety: createForm.variety.trim() || null,
        quality_grade: createForm.quality_grade,
        target_quantity: targetQty,
        unit: createForm.unit,
        target_price_per_unit: targetPrice,
        state: createForm.state.trim(),
        district: createForm.district.trim(),
        deadline_at: new Date(createForm.deadline_at).toISOString(),
        initial_status: createForm.initial_status,
        initial_listing_id: createForm.initial_listing_id || null,
        initial_contribution_quantity: initQty,
      });
      showToast({
        type: 'success',
        title: 'Selling pool created',
        description: `${created.title} is now ${formatStatusLabel(created.status)}.`,
      });
      setCreateOpen(false);
      setCreateForm((prev) => ({
        ...prev,
        title: '',
        description: '',
        crop_name: '',
        variety: '',
        target_quantity: '',
        target_price_per_unit: '',
        initial_listing_id: '',
        initial_contribution_quantity: '',
      }));
      setSelectedPool(created);
      await loadData();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Could not create pool',
        description: err instanceof ApiError ? err.message : 'Please check your input.',
      });
    } finally {
      setActionBusy(false);
    }
  };

  const handleJoinPool = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPool || !joinListingId || actionBusy) return;
    const qty = Number(joinQuantity);
    if (!Number.isFinite(qty) || qty <= 0) {
      showToast({ type: 'error', title: 'Enter a positive contribution quantity' });
      return;
    }
    setActionBusy(true);
    try {
      const updated = await joinPool(selectedPool.id, {
        listing_id: joinListingId,
        contributed_quantity: qty,
      });
      setSelectedPool(updated);
      setJoinListingId('');
      setJoinQuantity('');
      showToast({
        type: 'success',
        title: 'Contribution added to pool',
        description: `Reserved ${qty} ${updated.unit} cleanly.`,
      });
      await loadData();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Contribution failed',
        description: err instanceof ApiError ? err.message : 'Unable to join pool.',
      });
    } finally {
      setActionBusy(false);
    }
  };

  const handleWithdraw = async () => {
    if (!selectedPool || actionBusy) return;
    setActionBusy(true);
    try {
      const updated = await withdrawFromPool(selectedPool.id, withdrawReason.trim() || undefined);
      setSelectedPool(updated);
      setShowWithdrawForm(false);
      setWithdrawReason('');
      showToast({
        type: 'success',
        title: 'Withdrew from pool',
        description: 'Reserved quantity was restored back to your crop listing.',
      });
      await loadData();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Withdrawal blocked',
        description: err instanceof ApiError ? err.message : 'Unable to withdraw.',
      });
    } finally {
      setActionBusy(false);
    }
  };

  const handleLifecycleAction = async (
    action: 'open' | 'lock' | 'open-bidding' | 'cancel' | 'complete'
  ) => {
    if (!selectedPool || actionBusy) return;
    setActionBusy(true);
    try {
      let updated: GroupPoolDetail;
      if (action === 'open') updated = await openPool(selectedPool.id);
      else if (action === 'lock') updated = await lockPool(selectedPool.id);
      else if (action === 'open-bidding') updated = await openPoolBidding(selectedPool.id);
      else if (action === 'cancel') updated = await cancelPool(selectedPool.id, 'Cancelled by organizer');
      else updated = await completePool(selectedPool.id);

      setSelectedPool(updated);
      showToast({
        type: 'success',
        title: 'Pool status updated',
        description: `Pool is now ${formatStatusLabel(updated.status)}.`,
      });
      await loadData();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Action failed',
        description: err instanceof ApiError ? err.message : 'Unable to update pool.',
      });
    } finally {
      setActionBusy(false);
    }
  };

  const handleAcceptBid = async (bidId: string) => {
    if (!selectedPool || actionBusy) return;
    setActionBusy(true);
    try {
      const updated = await acceptPoolBid(selectedPool.id, bidId, {
        logistics_notes: acceptDeliveryNotes.trim() || undefined,
      });
      setSelectedPool(updated);
      setAcceptingBidId(null);
      setAcceptDeliveryNotes('');
      showToast({
        type: 'success',
        title: 'Buyer bid accepted',
        description: 'Collective order and pro-rata farmer allocations created.',
      });
      await loadData();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Could not accept bid',
        description: err instanceof ApiError ? err.message : 'Please try again.',
      });
    } finally {
      setActionBusy(false);
    }
  };

  const visiblePools = activeTab === 'my' ? myPools : pools;

  const totalAllocationINR = useMemo(
    () =>
      allocations
        .filter((a) => a.payout_status !== 'cancelled')
        .reduce((acc, a) => acc + Number(a.allocated_amount), 0),
    [allocations]
  );

  const settledAmountINR = useMemo(
    () =>
      allocations
        .filter((a) => a.payout_status === 'settled_manually')
        .reduce((acc, a) => acc + Number(a.allocated_amount), 0),
    [allocations]
  );

  const canWithdrawSelected = useMemo(() => {
    if (!selectedPool || !selectedPool.viewer_is_member) return false;
    if (selectedPool.status !== 'open' && selectedPool.status !== 'target_reached') return false;
    return !selectedPool.bids.some((b) =>
      ['pending', 'countered', 'accepted'].includes(b.status)
    );
  }, [selectedPool]);

  return (
    <DashboardLayout role="farmer">
      <PageHeader
        title={t.pools.title}
        subtitle={t.pools.subtitle}
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            <LiveSyncPill lastUpdatedAt={lastUpdatedAt} isSyncing={isSyncing} />
            <button
              type="button"
              onClick={() => setCreateOpen(true)}
              className="mm-btn-primary text-xs"
            >
              <PlusCircle className="h-4 w-4" />
              <span>{t.pools.createPoolBtn}</span>
            </button>
          </div>
        }
      />

      {/* Top KPI Summary */}
      <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label={activeTab === 'my' ? t.pools.myPoolsTab : t.pools.discoverTab}
          value={total}
          helperText="Verified collective selling pools"
          icon={<Users className="h-5 w-5" />}
          accent="forest"
          isDemo={false}
        />
        <StatCard
          label="Active Crop Lots Ready to Pool"
          value={myActiveCrops.length}
          helperText="Your clear active produce listings"
          icon={<Sprout className="h-5 w-5" />}
          accent="leaf"
          isDemo={false}
        />
        <StatCard
          label="My Allocated Value"
          value={totalAllocationINR}
          formatValue={(v) => formatINR(v)}
          helperText="Active collective order shares"
          icon={<Scale className="h-5 w-5" />}
          accent="gold"
          isDemo={false}
        />
        <StatCard
          label="Settled Manually"
          value={settledAmountINR}
          formatValue={(v) => formatINR(v)}
          helperText="Verified offline bank settlements"
          icon={<CheckCircle2 className="h-5 w-5" />}
          accent="forest"
          isDemo={false}
        />
      </div>

      {/* Navigation Tabs */}
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-forest-100 pb-3">
        <div className="flex flex-wrap gap-2">
          {(
            [
              { id: 'discover', label: t.pools.discoverTab },
              { id: 'my', label: t.pools.myPoolsTab },
              { id: 'allocations', label: `${t.pools.allocationsTab} (${allocations.length})` },
            ] as const
          ).map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => {
                setActiveTab(tab.id);
                setPage(1);
              }}
              className={`min-h-[40px] rounded-xl px-4 py-2 text-xs font-bold transition ${
                activeTab === tab.id
                  ? 'bg-forest text-white shadow-sm'
                  : 'border border-forest-100 bg-white text-slate-700 hover:bg-forest-50'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <button
          type="button"
          onClick={() => void loadData()}
          className="inline-flex min-h-[38px] items-center gap-1.5 rounded-xl border border-forest-200 bg-white px-3 py-1.5 text-xs font-bold text-forest-800 hover:bg-forest-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          <span>{t.admin.refresh}</span>
        </button>
      </div>

      {/* Filters for Discover/My */}
      {activeTab !== 'allocations' && (
        <div className="mb-6 grid grid-cols-1 gap-3 md:grid-cols-12">
          {activeTab === 'discover' && (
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
          )}
          <div className={activeTab === 'discover' ? 'md:col-span-3' : 'md:col-span-4'}>
            <select
              aria-label="Filter pool status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value as PoolStatus | '');
                setPage(1);
              }}
              className="mm-input text-xs"
            >
              <option value="">{t.pools.allStatuses}</option>
              <option value="draft">Draft</option>
              <option value="open">Open</option>
              <option value="target_reached">Target Reached</option>
              <option value="locked">Locked</option>
              <option value="bidding">Bidding</option>
              <option value="order_created">Order Created</option>
              <option value="completed">Completed</option>
              <option value="cancelled">Cancelled</option>
            </select>
          </div>
          {activeTab === 'discover' && (
            <div className="md:col-span-4">
              <select
                aria-label="Sort pools"
                value={sortBy}
                onChange={(e) => {
                  setSortBy(e.target.value as PoolSortBy);
                  setPage(1);
                }}
                className="mm-input text-xs"
              >
                <option value="newest">Newest Pools</option>
                <option value="fill_desc">Highest Pooled Quantity</option>
                <option value="target_desc">Largest Target Volume</option>
                <option value="deadline_asc">Nearest Deadline</option>
                <option value="price_asc">Lowest Target Price</option>
              </select>
            </div>
          )}
        </div>
      )}

      {/* Main Content */}
      {loading ? (
        <LoadingSpinner label={t.common.loadingData} />
      ) : error ? (
        <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
          <AlertCircle className="h-8 w-8 text-red-600" />
          <p className="mt-3 text-sm font-bold text-slate-900">{error}</p>
          <button type="button" onClick={() => void loadData()} className="mm-btn-primary mt-4 text-xs">
            <RefreshCw className="h-4 w-4" />
            <span>{t.pools.retry}</span>
          </button>
        </div>
      ) : activeTab === 'allocations' ? (
        allocations.length === 0 ? (
          <EmptyState
            icon={<PackageCheck className="h-7 w-7" />}
            title={t.pools.emptyAllocationsTitle}
            description={t.pools.emptyAllocationsDesc}
          />
        ) : (
          <div className="space-y-4">
            <div className="flex items-start gap-2.5 rounded-2xl border border-gold-300 bg-gold-50 p-4 text-xs text-gold-900">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-gold-700" />
              <p>{t.pools.manualSettlementNotice}</p>
            </div>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {allocations.map((alloc) => (
                <div key={alloc.id} className="mm-card space-y-3 p-5">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="text-xs font-bold text-leaf-700">{alloc.pool_title ?? 'Collective Pool'}</p>
                      <h3 className="text-base font-extrabold text-forest-900">
                        {alloc.order_number ?? 'Order'} • {alloc.crop_name}
                      </h3>
                    </div>
                    <span
                      className={`inline-flex rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(
                        alloc.payout_status
                      )}`}
                    >
                      {formatStatusLabel(alloc.payout_status)}
                    </span>
                  </div>
                  <div className="grid grid-cols-3 gap-2 rounded-xl bg-offwhite p-3 text-xs">
                    <div>
                      <p className="text-[11px] text-slate-500">{t.pools.allocatedQty}</p>
                      <p className="font-extrabold text-forest-900">
                        {alloc.allocated_quantity} {alloc.unit}
                      </p>
                    </div>
                    <div>
                      <p className="text-[11px] text-slate-500">Share</p>
                      <p className="font-extrabold text-forest-900">{alloc.allocation_share_percentage}%</p>
                    </div>
                    <div>
                      <p className="text-[11px] text-slate-500">Allocation Value</p>
                      <p className="font-extrabold text-forest">{formatINR(Number(alloc.allocated_amount))}</p>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-2 text-xs text-slate-600">
                    <span>
                      Buyer Payment: <strong>{formatStatusLabel(alloc.buyer_payment_status ?? 'pending')}</strong>
                      {alloc.settlement_reference ? ` • Ref: ${alloc.settlement_reference}` : ''}
                    </span>
                    <Link
                      to={getFarmerOrderDetailPath(alloc.order_id)}
                      className="font-bold text-forest hover:underline"
                    >
                      Open Order →
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )
      ) : visiblePools.length === 0 ? (
        <EmptyState
          icon={<Users className="h-7 w-7" />}
          title={activeTab === 'my' ? t.pools.emptyMyPoolsTitle : t.pools.emptyDiscoverTitle}
          description={activeTab === 'my' ? t.pools.emptyMyPoolsDesc : t.pools.emptyDiscoverDesc}
          action={
            <button
              type="button"
              onClick={() => setCreateOpen(true)}
              className="mm-btn-primary text-xs"
            >
              <PlusCircle className="h-4 w-4" />
              <span>{t.pools.createPoolBtn}</span>
            </button>
          }
        />
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
            {visiblePools.map((pool) => {
              const fillNum = Math.min(100, Math.max(0, Number(pool.fill_percentage)));
              return (
                <div key={pool.id} className="mm-card flex flex-col justify-between p-5">
                  <div>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span
                        className={`inline-flex rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(
                          pool.status
                        )}`}
                      >
                        {formatStatusLabel(pool.status)}
                      </span>
                      <div className="flex items-center gap-1.5">
                        {pool.is_demo && <DemoDataBadge />}
                        {pool.moderation_status !== 'clear' && (
                          <span className="rounded-full bg-red-100 px-2 py-0.5 text-[10px] font-bold text-red-700">
                            {formatStatusLabel(pool.moderation_status)}
                          </span>
                        )}
                      </div>
                    </div>

                    <h3 className="mt-3 text-base font-extrabold text-forest-900">{pool.title}</h3>
                    <p className="mt-1 text-xs font-semibold text-slate-600">
                      {pool.crop_name}
                      {pool.variety ? ` (${pool.variety})` : ''} • Grade {pool.quality_grade}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      {pool.district}, {pool.state} • Organizer: {pool.creator_name}
                    </p>

                    <div className="mt-4">
                      <div className="flex items-center justify-between text-xs font-bold text-slate-700">
                        <span>
                          {pool.current_quantity} / {pool.target_quantity} {pool.unit}
                        </span>
                        <span className="text-forest">{fillNum.toFixed(0)}%</span>
                      </div>
                      <div className="mt-1.5 h-2.5 w-full overflow-hidden rounded-full bg-forest-100">
                        <div
                          className="h-full rounded-full bg-leaf transition-all"
                          style={{ width: `${fillNum}%` }}
                        />
                      </div>
                    </div>

                    <div className="mt-4 grid grid-cols-3 gap-2 rounded-xl bg-offwhite p-2.5 text-center text-xs">
                      <div>
                        <p className="text-[10px] text-slate-500">{t.pools.targetPrice}</p>
                        <p className="font-extrabold text-forest">
                          {formatINR(Number(pool.target_price_per_unit))}/{pool.unit}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] text-slate-500">Farmers</p>
                        <p className="font-extrabold text-slate-800">{pool.member_count}</p>
                      </div>
                      <div>
                        <p className="text-[10px] text-slate-500">Bids</p>
                        <p className="font-extrabold text-slate-800">{pool.active_bids_count}</p>
                      </div>
                    </div>
                  </div>

                  <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
                    <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
                      <Clock className="h-3.5 w-3.5" />
                      {new Date(pool.deadline_at).toLocaleDateString()}
                    </span>
                    <button
                      type="button"
                      onClick={() => void openDetailModal(pool.id)}
                      className="mm-btn-primary min-h-[36px] px-3 py-1.5 text-xs"
                    >
                      {pool.viewer_is_member || pool.viewer_is_creator ? 'Manage Pool' : 'View & Contribute'}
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

      {/* Create Selling Pool Modal */}
      <Modal
        isOpen={createOpen}
        onClose={() => setCreateOpen(false)}
        title={t.pools.createPoolBtn}
        subtitle="Combine farmers' active crop lots cleanly to attract bulk buyer bids"
        maxWidthClass="max-w-2xl"
      >
        <form onSubmit={(e) => void handleCreatePool(e)} className="space-y-4 text-xs">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label className="mb-1 block font-bold text-slate-700">Pool Title *</label>
              <input
                type="text"
                required
                minLength={3}
                placeholder="e.g., Nashik Red Onion Grade-A Collective"
                value={createForm.title}
                onChange={(e) => setCreateForm({ ...createForm, title: e.target.value })}
                className="mm-input"
              />
            </div>

            <div>
              <label className="mb-1 block font-bold text-slate-700">Crop Name *</label>
              <input
                type="text"
                required
                placeholder="e.g., Onion, Wheat, Soybean"
                value={createForm.crop_name}
                onChange={(e) => setCreateForm({ ...createForm, crop_name: e.target.value })}
                className="mm-input"
              />
            </div>

            <div>
              <label className="mb-1 block font-bold text-slate-700">Category *</label>
              <select
                value={createForm.category}
                onChange={(e) => setCreateForm({ ...createForm, category: e.target.value })}
                className="mm-input"
              >
                {CATEGORIES.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block font-bold text-slate-700">Variety (Optional)</label>
              <input
                type="text"
                placeholder="e.g., Red Nasik"
                value={createForm.variety}
                onChange={(e) => setCreateForm({ ...createForm, variety: e.target.value })}
                className="mm-input"
              />
            </div>

            <div>
              <label className="mb-1 block font-bold text-slate-700">Quality Grade *</label>
              <select
                value={createForm.quality_grade}
                onChange={(e) =>
                  setCreateForm({ ...createForm, quality_grade: e.target.value as CropQualityGrade })
                }
                className="mm-input"
              >
                <option value="A">Grade A</option>
                <option value="B">Grade B</option>
                <option value="C">Grade C</option>
                <option value="organic">Organic</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block font-bold text-slate-700">{t.pools.targetQty} *</label>
              <input
                type="number"
                required
                min="0.001"
                step="0.001"
                placeholder="e.g., 100"
                value={createForm.target_quantity}
                onChange={(e) => setCreateForm({ ...createForm, target_quantity: e.target.value })}
                className="mm-input"
              />
            </div>

            <div>
              <label className="mb-1 block font-bold text-slate-700">Unit *</label>
              <select
                value={createForm.unit}
                onChange={(e) => setCreateForm({ ...createForm, unit: e.target.value as PoolUnit })}
                className="mm-input"
              >
                <option value="quintal">Quintal</option>
                <option value="kg">Kilogram (kg)</option>
                <option value="ton">Metric Ton</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block font-bold text-slate-700">{t.pools.targetPrice} (INR) *</label>
              <input
                type="number"
                required
                min="1"
                step="0.01"
                placeholder="e.g., 2350"
                value={createForm.target_price_per_unit}
                onChange={(e) =>
                  setCreateForm({ ...createForm, target_price_per_unit: e.target.value })
                }
                className="mm-input"
              />
            </div>

            <div>
              <label className="mb-1 block font-bold text-slate-700">{t.pools.deadlineLabel} *</label>
              <input
                type="datetime-local"
                required
                value={createForm.deadline_at}
                onChange={(e) => setCreateForm({ ...createForm, deadline_at: e.target.value })}
                className="mm-input"
              />
            </div>

            <div>
              <label className="mb-1 block font-bold text-slate-700">State *</label>
              <input
                type="text"
                required
                value={createForm.state}
                onChange={(e) => setCreateForm({ ...createForm, state: e.target.value })}
                className="mm-input"
              />
            </div>

            <div>
              <label className="mb-1 block font-bold text-slate-700">District *</label>
              <input
                type="text"
                required
                value={createForm.district}
                onChange={(e) => setCreateForm({ ...createForm, district: e.target.value })}
                className="mm-input"
              />
            </div>

            <div className="sm:col-span-2">
              <label className="mb-1 block font-bold text-slate-700">Pool Description (Optional)</label>
              <textarea
                rows={2}
                value={createForm.description}
                onChange={(e) => setCreateForm({ ...createForm, description: e.target.value })}
                placeholder="Describe quality standards, packing expectations, or regional pickup notes..."
                className="mm-input"
              />
            </div>

            <div>
              <label className="mb-1 block font-bold text-slate-700">Initial Visibility</label>
              <select
                value={createForm.initial_status}
                onChange={(e) =>
                  setCreateForm({
                    ...createForm,
                    initial_status: e.target.value as 'draft' | 'open',
                  })
                }
                className="mm-input"
              >
                <option value="open">Open for Farmer Contributions</option>
                <option value="draft">Save as Draft</option>
              </select>
            </div>

            {myActiveCrops.length > 0 && (
              <div>
                <label className="mb-1 block font-bold text-slate-700">
                  Optional First Contribution (Your Active Lot)
                </label>
                <select
                  value={createForm.initial_listing_id}
                  onChange={(e) => {
                    const selected = myActiveCrops.find((c) => c.id === e.target.value);
                    setCreateForm({
                      ...createForm,
                      initial_listing_id: e.target.value,
                      crop_name: selected ? selected.crop_name : createForm.crop_name,
                      category: selected ? selected.category : createForm.category,
                      variety: selected?.variety ?? createForm.variety,
                      quality_grade: selected ? selected.quality_grade : createForm.quality_grade,
                      unit:
                        selected && ['kg', 'quintal', 'ton'].includes(selected.unit)
                          ? (selected.unit as PoolUnit)
                          : createForm.unit,
                      initial_contribution_quantity: selected ? String(selected.quantity) : '',
                    });
                  }}
                  className="mm-input"
                >
                  <option value="">None (Create pool first)</option>
                  {myActiveCrops.map((crop) => (
                    <option key={crop.id} value={crop.id}>
                      {crop.crop_name} ({crop.quantity} {crop.unit}, Grade {crop.quality_grade})
                    </option>
                  ))}
                </select>
              </div>
            )}

            {createForm.initial_listing_id && (
              <div className="sm:col-span-2">
                <label className="mb-1 block font-bold text-slate-700">
                  Initial Contribution Quantity *
                </label>
                <input
                  type="number"
                  min="0.001"
                  step="0.001"
                  required
                  value={createForm.initial_contribution_quantity}
                  onChange={(e) =>
                    setCreateForm({
                      ...createForm,
                      initial_contribution_quantity: e.target.value,
                    })
                  }
                  className="mm-input"
                />
              </div>
            )}
          </div>

          <div className="flex justify-end gap-2 border-t border-slate-100 pt-3">
            <button
              type="button"
              onClick={() => setCreateOpen(false)}
              className="mm-btn-secondary min-h-[40px] px-4 py-2 text-xs"
            >
              {t.bidding.cancelAction}
            </button>
            <button
              type="submit"
              disabled={actionBusy}
              className="mm-btn-primary min-h-[40px] px-4 py-2 text-xs disabled:opacity-60"
            >
              {actionBusy ? 'Creating...' : t.pools.createPoolBtn}
            </button>
          </div>
        </form>
      </Modal>

      {/* Pool Detail & Actions Modal */}
      <Modal
        isOpen={Boolean(selectedPool) || loadingDetail}
        onClose={() => setSelectedPool(null)}
        title={selectedPool ? selectedPool.title : 'Loading pool...'}
        subtitle={
          selectedPool
            ? `${selectedPool.crop_name}${selectedPool.variety ? ` (${selectedPool.variety})` : ''} • Grade ${
                selectedPool.quality_grade
              } • ${selectedPool.district}, ${selectedPool.state}`
            : undefined
        }
        maxWidthClass="max-w-4xl"
      >
        {loadingDetail || !selectedPool ? (
          <LoadingSpinner label={t.common.loadingData} />
        ) : (
          <div className="space-y-5 text-xs">
            {/* Status Bar & Progress */}
            <div className="rounded-2xl border border-forest-100 bg-offwhite p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`inline-flex rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(
                      selectedPool.status
                    )}`}
                  >
                    {formatStatusLabel(selectedPool.status)}
                  </span>
                  {selectedPool.moderation_status !== 'clear' && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-red-100 px-2.5 py-0.5 text-[11px] font-bold text-red-700">
                      <ShieldAlert className="h-3.5 w-3.5" />
                      {formatStatusLabel(selectedPool.moderation_status)}
                      {selectedPool.moderation_reason ? `: ${selectedPool.moderation_reason}` : ''}
                    </span>
                  )}
                </div>
                <span className="font-semibold text-slate-600">
                  {t.pools.targetPrice}:{' '}
                  <strong className="text-forest">
                    {formatINR(Number(selectedPool.target_price_per_unit))}/{selectedPool.unit}
                  </strong>
                </span>
              </div>

              <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div>
                  <p className="text-[11px] text-slate-500">{t.pools.pooledQty}</p>
                  <p className="font-extrabold text-forest-900">
                    {selectedPool.current_quantity} / {selectedPool.target_quantity} {selectedPool.unit}
                  </p>
                </div>
                <div>
                  <p className="text-[11px] text-slate-500">{t.pools.remainingCap}</p>
                  <p className="font-extrabold text-slate-800">
                    {selectedPool.remaining_capacity} {selectedPool.unit}
                  </p>
                </div>
                <div>
                  <p className="text-[11px] text-slate-500">{t.pools.allocatedQty}</p>
                  <p className="font-extrabold text-slate-800">
                    {selectedPool.allocated_quantity} {selectedPool.unit}
                  </p>
                </div>
                <div>
                  <p className="text-[11px] text-slate-500">{t.pools.deadlineLabel}</p>
                  <p className="font-bold text-slate-800">
                    {new Date(selectedPool.deadline_at).toLocaleString()}
                  </p>
                </div>
              </div>
            </div>

            {/* Organizer Controls */}
            {selectedPool.viewer_is_creator && (
              <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-forest-100 bg-white p-3.5">
                <span className="mr-2 font-bold text-forest-900">Organizer Controls:</span>
                {selectedPool.status === 'draft' && (
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={() => void handleLifecycleAction('open')}
                    className="mm-btn-primary min-h-[34px] px-3 py-1 text-xs"
                  >
                    {t.pools.publishPoolBtn}
                  </button>
                )}
                {(selectedPool.status === 'open' || selectedPool.status === 'target_reached') &&
                  selectedPool.member_count > 0 && (
                    <button
                      type="button"
                      disabled={actionBusy}
                      onClick={() => void handleLifecycleAction('lock')}
                      className="mm-btn-secondary min-h-[34px] px-3 py-1 text-xs"
                    >
                      <Lock className="h-3.5 w-3.5" />
                      <span>{t.pools.lockPoolBtn}</span>
                    </button>
                  )}
                {(selectedPool.status === 'open' ||
                  selectedPool.status === 'target_reached' ||
                  selectedPool.status === 'locked') &&
                  selectedPool.member_count > 0 && (
                    <button
                      type="button"
                      disabled={actionBusy}
                      onClick={() => void handleLifecycleAction('open-bidding')}
                      className="mm-btn-gold min-h-[34px] px-3 py-1 text-xs"
                    >
                      <Gavel className="h-3.5 w-3.5" />
                      <span>{t.pools.openBiddingBtn}</span>
                    </button>
                  )}
                {selectedPool.status === 'order_created' && (
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={() => void handleLifecycleAction('complete')}
                    className="mm-btn-primary min-h-[34px] px-3 py-1 text-xs"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    <span>{t.pools.completePoolBtn}</span>
                  </button>
                )}
                {['draft', 'open', 'target_reached', 'locked', 'bidding'].includes(
                  selectedPool.status
                ) &&
                  Number(selectedPool.allocated_quantity) === 0 && (
                    <button
                      type="button"
                      disabled={actionBusy}
                      onClick={() => void handleLifecycleAction('cancel')}
                      className="inline-flex min-h-[34px] items-center gap-1 rounded-xl border border-red-200 bg-red-50 px-3 py-1 font-bold text-red-700 hover:bg-red-100"
                    >
                      <XCircle className="h-3.5 w-3.5" />
                      <span>{t.pools.cancelPoolBtn}</span>
                    </button>
                  )}
              </div>
            )}

            {/* Join or Withdraw Section */}
            {!selectedPool.viewer_is_member &&
              (selectedPool.status === 'open' || selectedPool.status === 'target_reached') &&
              Number(selectedPool.remaining_capacity) > 0 &&
              selectedPool.moderation_status === 'clear' && (
                <form
                  onSubmit={(e) => void handleJoinPool(e)}
                  className="space-y-3 rounded-2xl border border-leaf-200 bg-leaf-50/40 p-4"
                >
                  <div>
                    <h4 className="text-sm font-extrabold text-forest-900">{t.pools.contributeTitle}</h4>
                    <p className="text-slate-600">{t.pools.contributeDesc}</p>
                  </div>
                  {matchingCropsForSelected.length === 0 ? (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-white p-3">
                      <p className="text-slate-600">{t.pools.noMatchingListings}</p>
                      <Link to={ROUTES.FARMER.ADD_CROP} className="mm-btn-secondary min-h-[34px] px-3 py-1 text-xs">
                        {t.nav.addCrop}
                      </Link>
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-12">
                      <div className="sm:col-span-6">
                        <label className="mb-1 block font-bold text-slate-700">
                          {t.pools.selectListingLabel}
                        </label>
                        <select
                          required
                          value={joinListingId}
                          onChange={(e) => {
                            const id = e.target.value;
                            setJoinListingId(id);
                            const chosen = matchingCropsForSelected.find((c) => c.id === id);
                            if (chosen) {
                              const suggested = Math.min(
                                Number(chosen.quantity),
                                Number(selectedPool.remaining_capacity)
                              );
                              setJoinQuantity(String(suggested));
                            }
                          }}
                          className="mm-input bg-white"
                        >
                          <option value="">Select active listing...</option>
                          {matchingCropsForSelected.map((crop) => (
                            <option key={crop.id} value={crop.id}>
                              {crop.crop_name} ({crop.quantity} {crop.unit} @ ₹{crop.min_price_per_unit})
                            </option>
                          ))}
                        </select>
                      </div>
                      <div className="sm:col-span-3">
                        <label className="mb-1 block font-bold text-slate-700">
                          {t.pools.contributeQtyLabel}
                        </label>
                        <input
                          type="number"
                          required
                          min="0.001"
                          step="0.001"
                          max={Number(selectedPool.remaining_capacity)}
                          value={joinQuantity}
                          onChange={(e) => setJoinQuantity(e.target.value)}
                          className="mm-input bg-white"
                        />
                      </div>
                      <div className="flex items-end sm:col-span-3">
                        <button
                          type="submit"
                          disabled={actionBusy || !joinListingId}
                          className="mm-btn-primary w-full min-h-[40px] text-xs disabled:opacity-50"
                        >
                          {actionBusy ? 'Joining...' : t.pools.contributeBtn}
                        </button>
                      </div>
                    </div>
                  )}
                </form>
              )}

            {selectedPool.viewer_is_member && (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-forest-200 bg-forest-50 p-4">
                <div>
                  <p className="font-extrabold text-forest-900">
                    Your Active Contribution: {selectedPool.viewer_contributed_quantity} {selectedPool.unit}
                  </p>
                  <p className="text-slate-600">
                    {canWithdrawSelected
                      ? t.pools.withdrawConfirmDesc
                      : 'Pool contributions are locked or in bidding; withdrawals are closed.'}
                  </p>
                </div>
                {canWithdrawSelected && !showWithdrawForm && (
                  <button
                    type="button"
                    onClick={() => setShowWithdrawForm(true)}
                    className="inline-flex min-h-[36px] items-center gap-1 rounded-xl border border-red-200 bg-white px-3 py-1.5 font-bold text-red-700 hover:bg-red-50"
                  >
                    {t.pools.withdrawBtn}
                  </button>
                )}
              </div>
            )}

            {showWithdrawForm && (
              <div className="space-y-3 rounded-2xl border border-red-200 bg-red-50 p-4">
                <p className="font-bold text-red-900">{t.pools.withdrawConfirmTitle}</p>
                <input
                  type="text"
                  placeholder="Optional withdrawal reason..."
                  value={withdrawReason}
                  onChange={(e) => setWithdrawReason(e.target.value)}
                  className="mm-input bg-white"
                />
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={() => void handleWithdraw()}
                    className="rounded-xl bg-red-600 px-3 py-1.5 font-bold text-white hover:bg-red-700"
                  >
                    Confirm Withdrawal
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowWithdrawForm(false)}
                    className="mm-btn-secondary min-h-[34px] px-3 py-1 text-xs"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}

            {/* Members Table */}
            <div>
              <h4 className="mb-2 text-sm font-extrabold text-forest-900">
                {t.pools.membersTitle} ({selectedPool.members.filter((m) => m.status !== 'withdrawn').length})
              </h4>
              <div className="overflow-x-auto rounded-2xl border border-forest-100 bg-white">
                <table className="min-w-full divide-y divide-forest-100 text-left">
                  <thead className="bg-offwhite text-[11px] font-bold uppercase text-slate-500">
                    <tr>
                      <th className="px-3 py-2.5">Farmer</th>
                      <th className="px-3 py-2.5">Origin</th>
                      <th className="px-3 py-2.5">Contributed</th>
                      <th className="px-3 py-2.5">Share</th>
                      <th className="px-3 py-2.5">Allocated</th>
                      <th className="px-3 py-2.5">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {selectedPool.members.map((m) => (
                      <tr key={m.id} className={m.is_self ? 'bg-leaf-50/40' : undefined}>
                        <td className="px-3 py-2.5 font-bold text-forest-900">
                          {m.farmer_display_name}
                          {m.is_self && (
                            <span className="ml-1.5 rounded bg-forest px-1.5 py-0.5 text-[10px] text-white">
                              You
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-2.5 text-slate-600">
                          {m.district}, {m.state}
                        </td>
                        <td className="px-3 py-2.5 font-bold">
                          {m.contributed_quantity} {selectedPool.unit}
                        </td>
                        <td className="px-3 py-2.5">{m.share_percentage}%</td>
                        <td className="px-3 py-2.5">
                          {m.allocated_quantity} {selectedPool.unit}
                        </td>
                        <td className="px-3 py-2.5">
                          <span
                            className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-bold ${getStatusBadgeStyle(
                              m.status
                            )}`}
                          >
                            {formatStatusLabel(m.status)}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Bids Section */}
            <div>
              <h4 className="mb-2 text-sm font-extrabold text-forest-900">
                {t.pools.bidsTitle} ({selectedPool.bids.length})
              </h4>
              {selectedPool.bids.length === 0 ? (
                <p className="rounded-xl bg-offwhite p-3 text-slate-600">
                  No buyer bids visible yet.{' '}
                  {selectedPool.viewer_is_creator &&
                    selectedPool.status !== 'bidding' &&
                    'Open the pool for buyer bidding when ready.'}
                </p>
              ) : (
                <div className="space-y-2.5">
                  {selectedPool.bids.map((b) => (
                    <div
                      key={b.id}
                      className="flex flex-col gap-2 rounded-2xl border border-forest-100 bg-white p-3.5 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-extrabold text-forest-900">
                            {b.buyer.business_name || b.buyer.display_name}
                          </span>
                          <span className="text-slate-500">
                            ({b.buyer.district}, {b.buyer.state})
                          </span>
                          <span
                            className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-bold ${getStatusBadgeStyle(
                              b.status
                            )}`}
                          >
                            {formatStatusLabel(b.status)}
                          </span>
                        </div>
                        <p className="mt-1 font-bold text-forest">
                          ₹{b.offered_price_per_unit}/{selectedPool.unit} × {b.quantity_requested}{' '}
                          {selectedPool.unit} = {formatINR(Number(b.total_amount))}
                        </p>
                        {b.message && <p className="mt-0.5 text-slate-600">{b.message}</p>}
                      </div>

                      {selectedPool.viewer_is_creator &&
                        ['pending', 'countered'].includes(b.status) &&
                        ['target_reached', 'locked', 'bidding'].includes(selectedPool.status) && (
                          <div className="flex flex-col items-end gap-2">
                            {acceptingBidId === b.id ? (
                              <div className="flex flex-col gap-2 sm:w-64">
                                <input
                                  type="text"
                                  placeholder="Optional dispatch notes..."
                                  value={acceptDeliveryNotes}
                                  onChange={(e) => setAcceptDeliveryNotes(e.target.value)}
                                  className="mm-input text-xs"
                                />
                                <div className="flex gap-2">
                                  <button
                                    type="button"
                                    disabled={actionBusy}
                                    onClick={() => void handleAcceptBid(b.id)}
                                    className="mm-btn-primary min-h-[34px] flex-1 px-2.5 py-1 text-xs"
                                  >
                                    Confirm Accept
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => setAcceptingBidId(null)}
                                    className="mm-btn-secondary min-h-[34px] px-2.5 py-1 text-xs"
                                  >
                                    Cancel
                                  </button>
                                </div>
                              </div>
                            ) : (
                              <button
                                type="button"
                                onClick={() => setAcceptingBidId(b.id)}
                                className="mm-btn-gold min-h-[36px] px-3 py-1.5 text-xs"
                              >
                                {t.pools.acceptBidBtn}
                              </button>
                            )}
                          </div>
                        )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Linked Collective Orders & Viewer Allocations */}
            {(selectedPool.orders.length > 0 || selectedPool.allocations.length > 0) && (
              <div className="space-y-3 rounded-2xl border border-forest-100 bg-offwhite p-4">
                <div className="flex items-center justify-between">
                  <h4 className="flex items-center gap-1.5 text-sm font-extrabold text-forest-900">
                    <ShoppingBag className="h-4 w-4 text-forest" />
                    <span>{t.pools.ordersTitle}</span>
                  </h4>
                  <button
                    type="button"
                    onClick={() => void refreshSelectedAndList(selectedPool.id)}
                    className="font-bold text-forest hover:underline"
                  >
                    Refresh
                  </button>
                </div>

                {selectedPool.orders.map((ord) => (
                  <div
                    key={ord.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-white p-3"
                  >
                    <div>
                      <p className="font-extrabold text-forest-900">
                        {ord.order_number} • {ord.quantity} {ord.unit} • {formatINR(Number(ord.total_amount))}
                      </p>
                      <p className="text-slate-500">
                        Order: {formatStatusLabel(ord.status)} • Payment: {formatStatusLabel(ord.payment_status)}
                      </p>
                    </div>
                    <Link
                      to={getFarmerOrderDetailPath(ord.id)}
                      className="mm-btn-secondary min-h-[34px] px-3 py-1 text-xs"
                    >
                      Open Order Details
                    </Link>
                  </div>
                ))}

                {selectedPool.allocations.length > 0 && (
                  <div className="space-y-2">
                    <p className="text-[11px] font-bold text-slate-600">{t.pools.manualSettlementNotice}</p>
                    {selectedPool.allocations.map((alloc) => (
                      <div
                        key={alloc.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-forest-100 bg-white p-3"
                      >
                        <div>
                          <p className="font-bold text-forest-900">
                            Allocated Share: {alloc.allocated_quantity} {alloc.unit} (
                            {alloc.allocation_share_percentage}%) →{' '}
                            <span className="text-forest">{formatINR(Number(alloc.allocated_amount))}</span>
                          </p>
                          {alloc.settlement_reference && (
                            <p className="text-slate-500">
                              Settlement Ref: {alloc.settlement_reference}
                            </p>
                          )}
                        </div>
                        <span
                          className={`inline-flex rounded-full border px-2.5 py-0.5 text-[10px] font-bold ${getStatusBadgeStyle(
                            alloc.payout_status
                          )}`}
                        >
                          {formatStatusLabel(alloc.payout_status)}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </Modal>
    </DashboardLayout>
  );
};
