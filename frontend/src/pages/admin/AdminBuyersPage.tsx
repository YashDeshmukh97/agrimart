import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import {
  AdminBuyerDetail,
  AdminBuyerSummary,
  getAdminBuyerDetail,
  getAdminBuyers,
  updateAdminUserStatus,
} from '../../api/admin';
import { ApiError } from '../../api/client';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { DataTable, TableColumn } from '../../components/ui/DataTable';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { Modal } from '../../components/ui/Modal';
import { PageHeader } from '../../components/ui/PageHeader';
import { SearchBar } from '../../components/ui/SearchBar';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

export const AdminBuyersPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();

  const [items, setItems] = useState<AdminBuyerSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [search, setSearch] = useState('');
  const [activeFilter, setActiveFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [detail, setDetail] = useState<AdminBuyerDetail | null>(null);
  const [suspendTarget, setSuspendTarget] = useState<{
    buyer: AdminBuyerSummary;
    action: 'suspend' | 'reactivate';
  } | null>(null);
  const [reason, setReason] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const loadBuyers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getAdminBuyers({
        search,
        is_active: activeFilter,
        page,
        page_size: 15,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load buyers.');
    } finally {
      setLoading(false);
    }
  }, [search, activeFilter, page]);

  useEffect(() => {
    void loadBuyers();
  }, [loadBuyers]);

  const handleInspect = async (buyerId: string) => {
    try {
      setDetail(await getAdminBuyerDetail(buyerId));
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Load Failed',
        description: err instanceof ApiError ? err.message : 'Unable to fetch buyer profile.',
      });
    }
  };

  const handleToggleStatus = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!suspendTarget || reason.trim().length < 3 || submitting) return;
    setSubmitting(true);
    try {
      await updateAdminUserStatus(suspendTarget.buyer.user_id, {
        action: suspendTarget.action,
        reason: reason.trim(),
      });
      showToast({
        type: 'success',
        title: 'Buyer Updated',
        description: `${suspendTarget.buyer.full_name} (${suspendTarget.action})`,
      });
      setSuspendTarget(null);
      setReason('');
      await loadBuyers();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Update Failed',
        description: err instanceof ApiError ? err.message : 'Unable to update buyer.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const columns: TableColumn<AdminBuyerSummary>[] = [
    {
      key: 'name',
      header: 'Buyer / Business',
      render: (row) => (
        <div>
          <p className="font-bold text-forest-900">{row.full_name}</p>
          <p className="text-xs text-slate-500">
            {row.business_name ?? 'Buyer Account'}
            {row.business_type ? ` (${formatStatusLabel(row.business_type)})` : ''}
          </p>
        </div>
      ),
    },
    { key: 'loc', header: 'Location', render: (row) => `${row.district}, ${row.state}` },
    {
      key: 'stats',
      header: 'Bids / Orders',
      render: (row) =>
        `${row.bids_count} bids • ${row.orders_placed_count} orders (${row.completed_orders_count} done, ${row.cancelled_orders_count} cancelled)`,
    },
    {
      key: 'status',
      header: 'Status',
      render: (row) => (
        <span
          className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${
            row.is_active ? getStatusBadgeStyle('active') : getStatusBadgeStyle('suspended')
          }`}
        >
          {row.is_active ? 'Active' : 'Suspended'}
        </span>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (row) => (
        <div className="flex flex-wrap justify-end gap-1.5">
          <button
            type="button"
            onClick={() => void handleInspect(row.user_id)}
            className="rounded-lg border border-forest-200 px-2.5 py-1 text-xs font-bold text-forest hover:bg-forest-50"
          >
            {t.admin.inspect}
          </button>
          {row.is_active ? (
            <button
              type="button"
              onClick={() => {
                setSuspendTarget({ buyer: row, action: 'suspend' });
                setReason('');
              }}
              className="rounded-lg border border-red-200 px-2.5 py-1 text-xs font-bold text-red-700 hover:bg-red-50"
            >
              Suspend
            </button>
          ) : (
            <button
              type="button"
              onClick={() => {
                setSuspendTarget({ buyer: row, action: 'reactivate' });
                setReason('');
              }}
              className="rounded-lg border border-emerald-200 px-2.5 py-1 text-xs font-bold text-emerald-700 hover:bg-emerald-50"
            >
              Reactivate
            </button>
          )}
        </div>
      ),
    },
  ];

  return (
    <DashboardLayout role="admin">
      <PageHeader
        title={t.admin.buyersTitle}
        subtitle={t.admin.buyersSubtitle}
        actions={
          <button type="button" onClick={() => void loadBuyers()} className="mm-btn-secondary">
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
            <span>{t.admin.refresh}</span>
          </button>
        }
      />

      <div className="mm-card mb-6 flex flex-wrap items-center gap-3 p-4">
        <div className="w-full sm:w-64">
          <SearchBar
            value={search}
            onChange={(val) => {
              setSearch(val);
              setPage(1);
            }}
            placeholder="Buyer name, phone, district..."
          />
        </div>
        <select
          aria-label="Filter buyer status"
          value={activeFilter}
          onChange={(e) => {
            setActiveFilter(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-44"
        >
          <option value="all">All Accounts</option>
          <option value="true">Active</option>
          <option value="false">Suspended</option>
        </select>
      </div>

      {error && (
        <div className="mb-4 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="flex min-h-[220px] items-center justify-center">
          <LoadingSpinner size="lg" label={t.admin.loading} />
        </div>
      ) : (
        <div className="space-y-4">
          <DataTable
            columns={columns}
            data={items}
            rowKey={(row) => row.user_id}
            emptyTitle={t.admin.empty}
          />
          <div className="flex items-center justify-between text-xs text-slate-600">
            <span>Total buyers: {total}</span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="mm-btn-secondary px-3 py-1.5 disabled:opacity-50"
              >
                {t.admin.previous}
              </button>
              <span>
                {t.admin.pageOf} {page} / {totalPages}
              </span>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="mm-btn-secondary px-3 py-1.5 disabled:opacity-50"
              >
                {t.admin.next}
              </button>
            </div>
          </div>
        </div>
      )}

      <Modal
        isOpen={Boolean(detail)}
        onClose={() => setDetail(null)}
        title={detail ? `Buyer Details — ${detail.buyer.full_name}` : ''}
        maxWidthClass="max-w-2xl"
      >
        {detail && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-1 gap-3 rounded-xl bg-offwhite p-3.5 sm:grid-cols-2">
              <div>
                <p className="text-slate-500">Organization</p>
                <p className="font-bold text-forest-900">
                  {detail.buyer.business_name ?? 'N/A'} ({detail.buyer.business_type ?? '-'})
                </p>
              </div>
              <div>
                <p className="text-slate-500">GST / Mandi License</p>
                <p className="font-semibold text-slate-800">
                  {detail.buyer.gst_number ?? '-'} / {detail.buyer.mandi_license_no ?? '-'}
                </p>
              </div>
            </div>

            {detail.recent_orders.length > 0 && (
              <div>
                <h3 className="mb-1.5 font-bold text-forest-900">Recent Orders</h3>
                <div className="space-y-1.5">
                  {detail.recent_orders.map((o) => (
                    <div key={o.id} className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2">
                      <span className="font-semibold text-forest-900">
                        {o.order_number} • {o.crop_name}
                      </span>
                      <span>
                        {formatINR(Number(o.total_amount))} • {formatStatusLabel(o.status)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {detail.recent_bids.length > 0 && (
              <div>
                <h3 className="mb-1.5 font-bold text-forest-900">Recent Bids</h3>
                <div className="space-y-1.5">
                  {detail.recent_bids.map((b) => (
                    <div key={b.id} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
                      <span>
                        {b.crop_name} ({b.quantity_requested}) @ {formatINR(Number(b.offered_price_per_unit))}
                      </span>
                      <span className="font-bold">{formatStatusLabel(b.status)}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </Modal>

      <Modal
        isOpen={Boolean(suspendTarget)}
        onClose={() => setSuspendTarget(null)}
        title={t.admin.confirmAction}
        maxWidthClass="max-w-md"
      >
        {suspendTarget && (
          <form onSubmit={(e) => void handleToggleStatus(e)} className="space-y-4 text-xs">
            <p className="text-slate-700">
              Confirm <strong>{suspendTarget.action.toUpperCase()}</strong> for buyer{' '}
              <strong>{suspendTarget.buyer.full_name}</strong>?
            </p>
            <div>
              <label htmlFor="buyer-reason" className="mb-1 block font-bold text-slate-700">
                {t.admin.reasonLabel}
              </label>
              <textarea
                id="buyer-reason"
                required
                minLength={3}
                rows={3}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                className="mm-input"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setSuspendTarget(null)}
                className="mm-btn-secondary"
              >
                Cancel
              </button>
              <button type="submit" disabled={submitting} className="mm-btn-primary">
                {submitting ? 'Updating...' : 'Confirm'}
              </button>
            </div>
          </form>
        )}
      </Modal>
    </DashboardLayout>
  );
};
