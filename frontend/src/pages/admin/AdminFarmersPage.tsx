import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import {
  AdminFarmerSummary,
  getAdminFarmers,
  reactivateAdminFarmer,
  rejectAdminFarmer,
  suspendAdminFarmer,
  verifyAdminFarmer,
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
import { formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

type FarmerAction = 'verify' | 'reject' | 'suspend' | 'reactivate';

export const AdminFarmersPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();

  const [items, setItems] = useState<AdminFarmerSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [modalAction, setModalAction] = useState<{
    farmer: AdminFarmerSummary;
    action: FarmerAction;
  } | null>(null);
  const [reason, setReason] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const loadFarmers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getAdminFarmers({
        search,
        status: statusFilter,
        page,
        page_size: 15,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load farmers.');
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, page]);

  useEffect(() => {
    void loadFarmers();
  }, [loadFarmers]);

  const handleConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!modalAction || submitting) return;
    setSubmitting(true);
    try {
      const { farmer, action } = modalAction;
      if (action === 'verify') {
        await verifyAdminFarmer(farmer.user_id, reason.trim() || undefined);
      } else if (action === 'reject') {
        await rejectAdminFarmer(farmer.user_id, reason.trim());
      } else if (action === 'suspend') {
        await suspendAdminFarmer(farmer.user_id, reason.trim());
      } else {
        await reactivateAdminFarmer(farmer.user_id, reason.trim() || undefined);
      }
      showToast({
        type: 'success',
        title: 'Farmer Updated',
        description: `${farmer.full_name}: ${action}`,
      });
      setModalAction(null);
      setReason('');
      await loadFarmers();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Operation Failed',
        description: err instanceof ApiError ? err.message : 'Could not update farmer.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const columns: TableColumn<AdminFarmerSummary>[] = [
    {
      key: 'name',
      header: 'Farmer',
      render: (row) => (
        <div>
          <p className="font-bold text-forest-900">{row.full_name}</p>
          <p className="text-xs text-slate-500">
            {row.phone} • {row.fpo_name ?? 'Independent Farmer'}
          </p>
        </div>
      ),
    },
    {
      key: 'loc',
      header: 'Village / District',
      render: (row) => `${row.village_or_city ? `${row.village_or_city}, ` : ''}${row.district}, ${row.state}`,
    },
    {
      key: 'activity',
      header: 'Listings / Orders',
      render: (row) => `${row.crop_listing_count} crops • ${row.order_count} orders`,
    },
    {
      key: 'status',
      header: 'Status',
      render: (row) => (
        <span
          className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(row.effective_status)}`}
        >
          {formatStatusLabel(row.effective_status)}
        </span>
      ),
    },
    {
      key: 'actions',
      header: 'Moderation',
      align: 'right',
      render: (row) => (
        <div className="flex flex-wrap justify-end gap-1.5">
          {row.verification_status !== 'verified' && row.is_active && (
            <button
              type="button"
              onClick={() => {
                setModalAction({ farmer: row, action: 'verify' });
                setReason('');
              }}
              className="rounded-lg border border-emerald-200 px-2.5 py-1 text-xs font-bold text-emerald-700 hover:bg-emerald-50"
            >
              Verify
            </button>
          )}
          {row.verification_status === 'pending' && row.is_active && (
            <button
              type="button"
              onClick={() => {
                setModalAction({ farmer: row, action: 'reject' });
                setReason('');
              }}
              className="rounded-lg border border-amber-200 px-2.5 py-1 text-xs font-bold text-amber-800 hover:bg-amber-50"
            >
              Reject
            </button>
          )}
          {row.is_active ? (
            <button
              type="button"
              onClick={() => {
                setModalAction({ farmer: row, action: 'suspend' });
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
                setModalAction({ farmer: row, action: 'reactivate' });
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
        title={t.admin.farmersTitle}
        subtitle={t.admin.farmersSubtitle}
        actions={
          <button type="button" onClick={() => void loadFarmers()} className="mm-btn-secondary">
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
            placeholder="Farmer name, phone, district..."
          />
        </div>
        <select
          aria-label="Filter farmer verification status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-48"
        >
          <option value="all">All Statuses</option>
          <option value="pending">Pending Verification</option>
          <option value="verified">Verified</option>
          <option value="rejected">Rejected</option>
          <option value="suspended">Suspended</option>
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
            <span>Total farmers: {total}</span>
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
        isOpen={Boolean(modalAction)}
        onClose={() => setModalAction(null)}
        title={t.admin.confirmAction}
        maxWidthClass="max-w-md"
      >
        {modalAction && (
          <form onSubmit={(e) => void handleConfirm(e)} className="space-y-4 text-xs">
            <p className="text-slate-700">
              Confirm action <strong>{modalAction.action.toUpperCase()}</strong> for farmer{' '}
              <strong>{modalAction.farmer.full_name}</strong>?
            </p>
            <div>
              <label htmlFor="farmer-reason" className="mb-1 block font-bold text-slate-700">
                {modalAction.action === 'reject' || modalAction.action === 'suspend'
                  ? t.admin.reasonLabel
                  : 'Optional Audit Note'}
              </label>
              <textarea
                id="farmer-reason"
                rows={3}
                required={modalAction.action === 'reject' || modalAction.action === 'suspend'}
                minLength={
                  modalAction.action === 'reject' || modalAction.action === 'suspend' ? 3 : 0
                }
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                className="mm-input"
                placeholder="Reason or verification note..."
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setModalAction(null)}
                className="mm-btn-secondary"
              >
                Cancel
              </button>
              <button type="submit" disabled={submitting} className="mm-btn-primary">
                {submitting ? 'Saving...' : 'Confirm'}
              </button>
            </div>
          </form>
        )}
      </Modal>
    </DashboardLayout>
  );
};
