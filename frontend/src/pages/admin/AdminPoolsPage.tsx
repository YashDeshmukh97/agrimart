import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  CreditCard,
  RefreshCw,
  ShieldCheck,
  Users,
} from 'lucide-react';
import { ApiError } from '../../api/client';
import {
  adminListAllocations,
  adminListPools,
  adminModeratePool,
  adminSettleAllocation,
  AllocationPayoutStatus,
  getPoolDetail,
  GroupOrderAllocationItem,
  GroupPoolDetail,
  GroupPoolSummary,
  PoolModerationStatus,
} from '../../api/pools';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { EmptyState } from '../../components/ui/EmptyState';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { Modal } from '../../components/ui/Modal';
import { PageHeader } from '../../components/ui/PageHeader';
import { SearchBar } from '../../components/ui/SearchBar';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

type AdminPoolTab = 'moderation' | 'settlements';

export const AdminPoolsPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();

  const [tab, setTab] = useState<AdminPoolTab>('moderation');
  const [pools, setPools] = useState<GroupPoolSummary[]>([]);
  const [allocations, setAllocations] = useState<GroupOrderAllocationItem[]>([]);

  const [search, setSearch] = useState('');
  const [modFilter, setModFilter] = useState<PoolModerationStatus | ''>('');
  const [payoutFilter, setPayoutFilter] = useState<AllocationPayoutStatus | ''>('');
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Moderation modal state
  const [inspectPool, setInspectPool] = useState<GroupPoolDetail | null>(null);
  const [modStatus, setModStatus] = useState<PoolModerationStatus>('clear');
  const [modReason, setModReason] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Manual settlement modal state
  const [settleAlloc, setSettleAlloc] = useState<GroupOrderAllocationItem | null>(null);
  const [settlementRef, setSettlementRef] = useState('');
  const [settlementNote, setSettlementNote] = useState('');

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      if (tab === 'moderation') {
        const res = await adminListPools({
          moderation_status: (modFilter || undefined) as PoolModerationStatus | undefined,
          search: search || undefined,
          page,
          page_size: 15,
        });
        setPools(res.items);
        setTotalPages(res.total_pages);
      } else {
        const res = await adminListAllocations({
          payout_status: (payoutFilter || undefined) as AllocationPayoutStatus | undefined,
          page,
          page_size: 20,
        });
        setAllocations(res.items);
        setTotalPages(res.total_pages);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load admin pool records.');
    } finally {
      setLoading(false);
    }
  }, [modFilter, page, payoutFilter, search, tab]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleOpenInspect = async (poolId: string) => {
    try {
      const detail = await getPoolDetail(poolId);
      setInspectPool(detail);
      setModStatus(detail.moderation_status);
      setModReason(detail.moderation_reason ?? '');
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Unable to inspect pool',
        description: err instanceof ApiError ? err.message : 'Please try again.',
      });
    }
  };

  const handleModerateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inspectPool || submitting) return;
    if (modStatus !== 'clear' && !modReason.trim()) {
      showToast({
        type: 'error',
        title: 'Moderation reason is required',
        description: 'Enter an administrative reason when flagging, reviewing, or archiving a pool.',
      });
      return;
    }
    setSubmitting(true);
    try {
      const updated = await adminModeratePool(inspectPool.id, {
        moderation_status: modStatus,
        moderation_reason: modReason.trim() || undefined,
      });
      setInspectPool(updated);
      showToast({
        type: 'success',
        title: 'Pool moderation updated',
        description: `${updated.title} is now ${formatStatusLabel(updated.moderation_status)}.`,
      });
      await loadData();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Moderation failed',
        description: err instanceof ApiError ? err.message : 'Unable to update moderation status.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleSettleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settleAlloc || submitting) return;
    if (settlementRef.trim().length < 3) {
      showToast({ type: 'error', title: 'Enter a valid UTR / settlement reference' });
      return;
    }
    setSubmitting(true);
    try {
      await adminSettleAllocation(settleAlloc.id, {
        settlement_reference: settlementRef.trim(),
        settlement_note: settlementNote.trim() || undefined,
      });
      showToast({
        type: 'success',
        title: 'Manual settlement recorded',
        description: `Farmer payout for ${settleAlloc.farmer_name} (${formatINR(
          Number(settleAlloc.allocated_amount)
        )}) marked settled manually.`,
      });
      setSettleAlloc(null);
      setSettlementRef('');
      setSettlementNote('');
      await loadData();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Settlement failed',
        description: err instanceof ApiError ? err.message : 'Unable to record settlement.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <DashboardLayout role="admin">
      <PageHeader title={t.pools.adminTitle} subtitle={t.pools.adminSubtitle} />

      <div className="mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-forest-100 pb-3">
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => {
              setTab('moderation');
              setPage(1);
            }}
            className={`min-h-[40px] rounded-xl px-4 py-2 text-xs font-bold transition ${
              tab === 'moderation'
                ? 'bg-forest text-white shadow-sm'
                : 'border border-forest-100 bg-white text-slate-700 hover:bg-forest-50'
            }`}
          >
            {t.pools.moderationTab}
          </button>
          <button
            type="button"
            onClick={() => {
              setTab('settlements');
              setPage(1);
            }}
            className={`min-h-[40px] rounded-xl px-4 py-2 text-xs font-bold transition ${
              tab === 'settlements'
                ? 'bg-forest text-white shadow-sm'
                : 'border border-forest-100 bg-white text-slate-700 hover:bg-forest-50'
            }`}
          >
            {t.pools.settlementsTab}
          </button>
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

      {/* Filters */}
      {tab === 'moderation' ? (
        <div className="mb-5 grid grid-cols-1 gap-3 md:grid-cols-12">
          <div className="md:col-span-6">
            <SearchBar
              value={search}
              onChange={(val) => {
                setSearch(val);
                setPage(1);
              }}
              placeholder={t.pools.searchPlaceholder}
            />
          </div>
          <div className="md:col-span-6">
            <select
              aria-label="Filter moderation status"
              value={modFilter}
              onChange={(e) => {
                setModFilter(e.target.value as PoolModerationStatus | '');
                setPage(1);
              }}
              className="mm-input text-xs"
            >
              <option value="">All Moderation States</option>
              <option value="clear">Clear</option>
              <option value="flagged">Flagged</option>
              <option value="under_review">Under Review</option>
              <option value="archived_by_admin">Archived by Admin</option>
            </select>
          </div>
        </div>
      ) : (
        <div className="mb-5 space-y-3">
          <div className="flex items-start gap-2.5 rounded-2xl border border-gold-300 bg-gold-50 p-4 text-xs text-gold-900">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-gold-700" />
            <p>
              <strong>Manual Settlement Audit Mode:</strong> Automated bank payouts remain disabled. Administrators may record manual settlement references only after verified buyer payment capture.
            </p>
          </div>
          <div className="max-w-xs">
            <select
              aria-label="Filter payout status"
              value={payoutFilter}
              onChange={(e) => {
                setPayoutFilter(e.target.value as AllocationPayoutStatus | '');
                setPage(1);
              }}
              className="mm-input text-xs"
            >
              <option value="">All Payout Statuses</option>
              <option value="ready_for_manual_payout">Ready for Manual Payout</option>
              <option value="pending_settlement">Pending Settlement (Buyer Unpaid)</option>
              <option value="settled_manually">Settled Manually</option>
              <option value="cancelled">Cancelled</option>
            </select>
          </div>
        </div>
      )}

      {loading ? (
        <LoadingSpinner label={t.admin.loading} />
      ) : error ? (
        <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
          <AlertCircle className="h-8 w-8 text-red-600" />
          <p className="mt-3 text-sm font-bold text-slate-900">{error}</p>
          <button type="button" onClick={() => void loadData()} className="mm-btn-primary mt-4 text-xs">
            {t.pools.retry}
          </button>
        </div>
      ) : tab === 'moderation' ? (
        pools.length === 0 ? (
          <EmptyState
            icon={<Users className="h-7 w-7" />}
            title="No selling pools found"
            description="Adjust moderation filters or search query to inspect collective selling pools."
          />
        ) : (
          <div className="overflow-x-auto rounded-2xl border border-forest-100 bg-white">
            <table className="min-w-full divide-y divide-forest-100 text-left text-xs">
              <thead className="bg-offwhite text-[11px] font-bold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Pool Title</th>
                  <th className="px-4 py-3">Crop & Region</th>
                  <th className="px-4 py-3">Organizer</th>
                  <th className="px-4 py-3">Volume</th>
                  <th className="px-4 py-3">Pool Status</th>
                  <th className="px-4 py-3">Moderation</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {pools.map((p) => (
                  <tr key={p.id}>
                    <td className="px-4 py-3 font-extrabold text-forest-900">{p.title}</td>
                    <td className="px-4 py-3 text-slate-600">
                      {p.crop_name} • {p.district}, {p.state}
                    </td>
                    <td className="px-4 py-3 text-slate-700">{p.creator_name}</td>
                    <td className="px-4 py-3 font-bold">
                      {p.current_quantity} / {p.target_quantity} {p.unit}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-bold ${getStatusBadgeStyle(
                          p.status
                        )}`}
                      >
                        {formatStatusLabel(p.status)}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-bold ${getStatusBadgeStyle(
                          p.moderation_status
                        )}`}
                      >
                        {formatStatusLabel(p.moderation_status)}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => void handleOpenInspect(p.id)}
                        className="mm-btn-secondary min-h-[32px] px-3 py-1 text-xs"
                      >
                        {t.admin.inspect}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      ) : allocations.length === 0 ? (
        <EmptyState
          icon={<CreditCard className="h-7 w-7" />}
          title="No collective allocations found"
          description="Allocations appear automatically when a collective pool bid is accepted into a buyer order."
        />
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-forest-100 bg-white">
          <table className="min-w-full divide-y divide-forest-100 text-left text-xs">
            <thead className="bg-offwhite text-[11px] font-bold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Order & Pool</th>
                <th className="px-4 py-3">Farmer</th>
                <th className="px-4 py-3">Origin</th>
                <th className="px-4 py-3">Allocated Share</th>
                <th className="px-4 py-3">Amount (INR)</th>
                <th className="px-4 py-3">Buyer Payment</th>
                <th className="px-4 py-3">Payout Status</th>
                <th className="px-4 py-3 text-right">Settlement</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {allocations.map((alloc) => (
                <tr key={alloc.id}>
                  <td className="px-4 py-3">
                    <p className="font-extrabold text-forest-900">{alloc.order_number ?? alloc.order_id}</p>
                    <p className="text-[11px] text-slate-500">{alloc.pool_title ?? alloc.crop_name}</p>
                  </td>
                  <td className="px-4 py-3 font-bold text-slate-800">{alloc.farmer_name}</td>
                  <td className="px-4 py-3 text-slate-600">
                    {alloc.pickup_district}, {alloc.pickup_state}
                  </td>
                  <td className="px-4 py-3 font-bold">
                    {alloc.allocated_quantity} {alloc.unit} ({alloc.allocation_share_percentage}%)
                  </td>
                  <td className="px-4 py-3 font-extrabold text-forest">
                    {formatINR(Number(alloc.allocated_amount))}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-bold ${getStatusBadgeStyle(
                        alloc.buyer_payment_status ?? 'pending'
                      )}`}
                    >
                      {formatStatusLabel(alloc.buyer_payment_status ?? 'pending')}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-bold ${getStatusBadgeStyle(
                        alloc.payout_status
                      )}`}
                    >
                      {formatStatusLabel(alloc.payout_status)}
                    </span>
                    {alloc.settlement_reference && (
                      <p className="mt-1 text-[10px] text-slate-500">Ref: {alloc.settlement_reference}</p>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right">
                    {alloc.payout_status === 'ready_for_manual_payout' ? (
                      <button
                        type="button"
                        onClick={() => {
                          setSettleAlloc(alloc);
                          setSettlementRef('');
                          setSettlementNote('');
                        }}
                        className="mm-btn-primary min-h-[32px] px-3 py-1 text-xs"
                      >
                        Settle Manually
                      </button>
                    ) : alloc.payout_status === 'settled_manually' ? (
                      <span className="inline-flex items-center gap-1 text-[11px] font-bold text-emerald-700">
                        <CheckCircle2 className="h-3.5 w-3.5" /> Verified
                      </span>
                    ) : (
                      <span className="text-[11px] text-slate-400">Awaiting Payment</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {totalPages > 1 && (
        <div className="mt-5 flex items-center justify-center gap-3">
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

      {/* Inspect & Moderate Modal */}
      <Modal
        isOpen={Boolean(inspectPool)}
        onClose={() => setInspectPool(null)}
        title={inspectPool ? inspectPool.title : 'Inspect Pool'}
        subtitle={
          inspectPool
            ? `${inspectPool.crop_name} • ${inspectPool.district}, ${inspectPool.state}`
            : undefined
        }
        maxWidthClass="max-w-2xl"
      >
        {inspectPool && (
          <form onSubmit={(e) => void handleModerateSubmit(e)} className="space-y-4 text-xs">
            <div className="grid grid-cols-3 gap-3 rounded-2xl bg-offwhite p-3.5">
              <div>
                <p className="text-[11px] text-slate-500">Pooled / Target</p>
                <p className="font-extrabold text-forest-900">
                  {inspectPool.current_quantity} / {inspectPool.target_quantity} {inspectPool.unit}
                </p>
              </div>
              <div>
                <p className="text-[11px] text-slate-500">Farmers</p>
                <p className="font-extrabold">{inspectPool.member_count}</p>
              </div>
              <div>
                <p className="text-[11px] text-slate-500">Orders</p>
                <p className="font-extrabold">{inspectPool.order_count}</p>
              </div>
            </div>

            <div>
              <label className="mb-1 block font-bold text-slate-700">Moderation Decision</label>
              <select
                value={modStatus}
                onChange={(e) => setModStatus(e.target.value as PoolModerationStatus)}
                className="mm-input"
              >
                <option value="clear">Clear (Visible in Marketplace)</option>
                <option value="flagged">Flagged (Hidden from Discovery)</option>
                <option value="under_review">Under Review (Hidden from Discovery)</option>
                <option value="archived_by_admin">Archived by Admin</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block font-bold text-slate-700">
                {t.admin.reasonLabel}
              </label>
              <textarea
                rows={3}
                value={modReason}
                onChange={(e) => setModReason(e.target.value)}
                placeholder="Document audit reason for pool moderation state..."
                className="mm-input"
              />
            </div>

            <div className="flex justify-end gap-2 border-t border-slate-100 pt-3">
              <button
                type="button"
                onClick={() => setInspectPool(null)}
                className="mm-btn-secondary min-h-[38px] px-4 py-1.5 text-xs"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="mm-btn-primary min-h-[38px] px-4 py-1.5 text-xs disabled:opacity-60"
              >
                <ShieldCheck className="h-4 w-4" />
                <span>{submitting ? 'Saving...' : t.admin.confirmAction}</span>
              </button>
            </div>
          </form>
        )}
      </Modal>

      {/* Manual Settlement Modal */}
      <Modal
        isOpen={Boolean(settleAlloc)}
        onClose={() => setSettleAlloc(null)}
        title={t.pools.recordSettlementBtn}
        subtitle={
          settleAlloc
            ? `${settleAlloc.farmer_name} • ${settleAlloc.order_number ?? ''} • ${formatINR(
                Number(settleAlloc.allocated_amount)
              )}`
            : undefined
        }
        maxWidthClass="max-w-md"
      >
        {settleAlloc && (
          <form onSubmit={(e) => void handleSettleSubmit(e)} className="space-y-4 text-xs">
            <p className="rounded-xl bg-offwhite p-3 text-slate-700">
              Confirm offline bank disbursement for <strong>{settleAlloc.farmer_name}</strong> ({settleAlloc.allocated_quantity}{' '}
              {settleAlloc.unit} • <strong>{formatINR(Number(settleAlloc.allocated_amount))}</strong>).
            </p>
            <div>
              <label className="mb-1 block font-bold text-slate-700">
                {t.pools.settlementRefLabel}
              </label>
              <input
                type="text"
                required
                minLength={3}
                placeholder="e.g., UTR-NEFT-20261210-001"
                value={settlementRef}
                onChange={(e) => setSettlementRef(e.target.value)}
                className="mm-input"
              />
            </div>
            <div>
              <label className="mb-1 block font-bold text-slate-700">
                {t.pools.settlementNoteLabel}
              </label>
              <textarea
                rows={2}
                placeholder="Bank transfer verification remarks..."
                value={settlementNote}
                onChange={(e) => setSettlementNote(e.target.value)}
                className="mm-input"
              />
            </div>
            <div className="flex justify-end gap-2 border-t border-slate-100 pt-3">
              <button
                type="button"
                onClick={() => setSettleAlloc(null)}
                className="mm-btn-secondary min-h-[38px] px-4 py-1.5 text-xs"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="mm-btn-primary min-h-[38px] px-4 py-1.5 text-xs disabled:opacity-60"
              >
                {submitting ? 'Recording...' : t.pools.recordSettlementBtn}
              </button>
            </div>
          </form>
        )}
      </Modal>
    </DashboardLayout>
  );
};
