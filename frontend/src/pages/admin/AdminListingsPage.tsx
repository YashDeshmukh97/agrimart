import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import {
  AdminCropDetail,
  AdminCropSummary,
  CropModerationAction,
  getAdminCropDetail,
  getAdminCrops,
  moderateAdminCrop,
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

export const AdminListingsPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();

  const [items, setItems] = useState<AdminCropSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);

  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [moderationFilter, setModerationFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [detail, setDetail] = useState<AdminCropDetail | null>(null);
  const [modAction, setModAction] = useState<{
    crop: AdminCropSummary;
    action: CropModerationAction;
  } | null>(null);
  const [reason, setReason] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const loadCrops = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getAdminCrops({
        search,
        category,
        status: statusFilter,
        moderation_status: moderationFilter,
        page,
        page_size: 15,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load crop listings.');
    } finally {
      setLoading(false);
    }
  }, [search, category, statusFilter, moderationFilter, page]);

  useEffect(() => {
    void loadCrops();
  }, [loadCrops]);

  const handleInspect = async (cropId: string) => {
    try {
      setDetail(await getAdminCropDetail(cropId));
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Load Failed',
        description: err instanceof ApiError ? err.message : 'Could not load crop detail.',
      });
    }
  };

  const handleModerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!modAction || reason.trim().length < 3 || submitting) return;
    setSubmitting(true);
    try {
      const updated = await moderateAdminCrop(modAction.crop.id, {
        action: modAction.action,
        reason: reason.trim(),
      });
      showToast({
        type: 'success',
        title: 'Moderation Recorded',
        description: `${modAction.crop.crop_name}: ${modAction.action}`,
      });
      setModAction(null);
      setReason('');
      setDetail(updated);
      await loadCrops();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Moderation Blocked',
        description: err instanceof ApiError ? err.message : 'Action rejected by lifecycle lock.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const columns: TableColumn<AdminCropSummary>[] = [
    {
      key: 'crop',
      header: 'Crop',
      render: (row) => (
        <div>
          <p className="font-bold text-forest-900">
            {row.crop_name}{row.variety ? ` (${row.variety})` : ''}
          </p>
          <p className="text-xs text-slate-500">
            {row.category} • {row.farmer_name} ({row.farmer_district})
          </p>
        </div>
      ),
    },
    {
      key: 'qty',
      header: 'Stock & Min Price',
      render: (row) => `${row.quantity} ${row.unit} @ ${formatINR(Number(row.min_price_per_unit))}`,
    },
    {
      key: 'status',
      header: 'Lifecycle Status',
      render: (row) => (
        <span
          className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(row.status)}`}
        >
          {formatStatusLabel(row.status)}
        </span>
      ),
    },
    {
      key: 'moderation',
      header: 'Moderation',
      render: (row) => (
        <span
          className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(row.moderation_status)}`}
        >
          {formatStatusLabel(row.moderation_status)}
        </span>
      ),
    },
    {
      key: 'actions',
      header: 'Review',
      align: 'right',
      render: (row) => (
        <button
          type="button"
          onClick={() => void handleInspect(row.id)}
          className="rounded-lg border border-forest-200 px-2.5 py-1 text-xs font-bold text-forest hover:bg-forest-50"
        >
          {t.admin.inspect}
        </button>
      ),
    },
  ];

  return (
    <DashboardLayout role="admin">
      <PageHeader
        title={t.admin.cropsTitle}
        subtitle={t.admin.cropsSubtitle}
        actions={
          <button type="button" onClick={() => void loadCrops()} className="mm-btn-secondary">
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
            placeholder="Crop name, variety, district..."
          />
        </div>
        <select
          aria-label="Filter category"
          value={category}
          onChange={(e) => {
            setCategory(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-40"
        >
          <option value="all">All Categories</option>
          <option value="Vegetables">Vegetables</option>
          <option value="Grains">Grains</option>
          <option value="Pulses">Pulses</option>
          <option value="Fruits">Fruits</option>
          <option value="Oilseeds">Oilseeds</option>
          <option value="Spices">Spices</option>
        </select>
        <select
          aria-label="Filter listing status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-40"
        >
          <option value="all">All Statuses</option>
          <option value="active">Active</option>
          <option value="draft">Draft</option>
          <option value="reserved">Reserved</option>
          <option value="sold">Sold</option>
          <option value="archived">Archived</option>
        </select>
        <select
          aria-label="Filter moderation state"
          value={moderationFilter}
          onChange={(e) => {
            setModerationFilter(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-44"
        >
          <option value="all">All Moderation</option>
          <option value="clear">Clear</option>
          <option value="flagged">Flagged</option>
          <option value="under_review">Under Review</option>
          <option value="archived_by_admin">Archived by Admin</option>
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
            rowKey={(row) => row.id}
            emptyTitle={t.admin.empty}
          />
          <div className="flex items-center justify-between text-xs text-slate-600">
            <span>Total listings: {total}</span>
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
        title={detail ? `Moderation — ${detail.crop.crop_name}` : ''}
        maxWidthClass="max-w-2xl"
      >
        {detail && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3 rounded-xl bg-offwhite p-3.5 sm:grid-cols-4">
              <div>
                <p className="text-slate-500">Status</p>
                <p className="font-bold text-forest-900">{formatStatusLabel(detail.crop.status)}</p>
              </div>
              <div>
                <p className="text-slate-500">Moderation</p>
                <p className="font-bold text-forest-900">
                  {formatStatusLabel(detail.crop.moderation_status)}
                </p>
              </div>
              <div>
                <p className="text-slate-500">Archive Reason</p>
                <p className="font-bold text-slate-800">{detail.crop.archive_reason ?? 'None'}</p>
              </div>
              <div>
                <p className="text-slate-500">Bids / Orders</p>
                <p className="font-bold text-slate-800">
                  {detail.bids_count} / {detail.orders_count}
                </p>
              </div>
            </div>

            {detail.crop.moderation_note && (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-amber-900">
                <strong>Latest Moderation Note:</strong> {detail.crop.moderation_note}
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => {
                  setModAction({ crop: detail.crop, action: 'flag' });
                  setReason('');
                }}
                className="rounded-lg border border-amber-200 px-3 py-1.5 font-bold text-amber-800 hover:bg-amber-50"
              >
                Flag Suspicious
              </button>
              <button
                type="button"
                onClick={() => {
                  setModAction({ crop: detail.crop, action: 'under_review' });
                  setReason('');
                }}
                className="rounded-lg border border-amber-200 px-3 py-1.5 font-bold text-amber-800 hover:bg-amber-50"
              >
                Mark Under Review
              </button>
              {detail.crop.moderation_status !== 'clear' && detail.crop.status !== 'archived' && (
                <button
                  type="button"
                  onClick={() => {
                    setModAction({ crop: detail.crop, action: 'clear' });
                    setReason('');
                  }}
                  className="rounded-lg border border-emerald-200 px-3 py-1.5 font-bold text-emerald-700 hover:bg-emerald-50"
                >
                  Clear Flag
                </button>
              )}
              {detail.crop.status !== 'archived' && (
                <button
                  type="button"
                  onClick={() => {
                    setModAction({ crop: detail.crop, action: 'archive' });
                    setReason('');
                  }}
                  className="rounded-lg border border-red-200 px-3 py-1.5 font-bold text-red-700 hover:bg-red-50"
                >
                  Archive Listing
                </button>
              )}
              {detail.crop.status === 'archived' &&
                detail.crop.archive_reason === 'admin_moderation' &&
                !detail.has_historical_relations &&
                Number(detail.crop.quantity) > 0 && (
                  <button
                    type="button"
                    onClick={() => {
                      setModAction({ crop: detail.crop, action: 'restore' });
                      setReason('');
                    }}
                    className="rounded-lg border border-emerald-200 px-3 py-1.5 font-bold text-emerald-700 hover:bg-emerald-50"
                  >
                    Restore to Draft
                  </button>
                )}
            </div>

            {detail.moderation_history.length > 0 && (
              <div>
                <h3 className="mb-1.5 font-bold text-forest-900">Moderation Decision History</h3>
                <div className="space-y-1.5">
                  {detail.moderation_history.map((log) => (
                    <div key={log.id} className="rounded-lg bg-slate-50 px-3 py-2">
                      <p className="font-bold text-slate-800">
                        {log.action} — {log.admin_name}
                      </p>
                      <p className="text-slate-600">{String(log.details?.reason ?? '')}</p>
                      <p className="text-[11px] text-slate-400">
                        {new Date(log.created_at).toLocaleString('en-IN')}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </Modal>

      <Modal
        isOpen={Boolean(modAction)}
        onClose={() => setModAction(null)}
        title={t.admin.confirmAction}
        maxWidthClass="max-w-md"
      >
        {modAction && (
          <form onSubmit={(e) => void handleModerate(e)} className="space-y-4 text-xs">
            <p>
              Confirm <strong>{modAction.action.toUpperCase()}</strong> for{' '}
              <strong>{modAction.crop.crop_name}</strong>? Inventory quantities and transaction
              history remain untouched.
            </p>
            <div>
              <label htmlFor="crop-mod-reason" className="mb-1 block font-bold text-slate-700">
                {t.admin.reasonLabel}
              </label>
              <textarea
                id="crop-mod-reason"
                required
                minLength={3}
                rows={3}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                className="mm-input"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setModAction(null)} className="mm-btn-secondary">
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
