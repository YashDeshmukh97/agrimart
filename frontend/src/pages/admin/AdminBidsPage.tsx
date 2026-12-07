import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import {
  AdminBidDetail,
  AdminBidSummary,
  getAdminBidDetail,
  getAdminBids,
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

export const AdminBidsPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();

  const [items, setItems] = useState<AdminBidSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [detail, setDetail] = useState<AdminBidDetail | null>(null);

  const loadBids = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getAdminBids({
        search,
        status: statusFilter,
        page,
        page_size: 15,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load bids.');
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, page]);

  useEffect(() => {
    void loadBids();
  }, [loadBids]);

  const handleInspect = async (bidId: string) => {
    try {
      setDetail(await getAdminBidDetail(bidId));
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Load Failed',
        description: err instanceof ApiError ? err.message : 'Could not fetch bid history.',
      });
    }
  };

  const columns: TableColumn<AdminBidSummary>[] = [
    {
      key: 'crop',
      header: 'Bid Target',
      render: (row) => (
        <div>
          <p className="font-bold text-forest-900">{row.crop_name}</p>
          <p className="text-xs text-slate-500">
            {row.buyer_name} → {row.farmer_name ?? 'Pool'}
          </p>
        </div>
      ),
    },
    {
      key: 'offer',
      header: 'Offer',
      render: (row) =>
        `${row.quantity_requested} @ ${formatINR(Number(row.offered_price_per_unit))} (${formatINR(Number(row.total_amount))})`,
    },
    {
      key: 'status',
      header: 'Status',
      render: (row) => (
        <span
          className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(row.status)}`}
        >
          {formatStatusLabel(row.status)}
        </span>
      ),
    },
    {
      key: 'created',
      header: 'Date',
      render: (row) => new Date(row.created_at).toLocaleDateString('en-IN'),
    },
    {
      key: 'action',
      header: 'Timeline',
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
        title={t.admin.bidsTitle}
        subtitle={t.admin.bidsSubtitle}
        actions={
          <button type="button" onClick={() => void loadBids()} className="mm-btn-secondary">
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
            placeholder="Crop name or buyer..."
          />
        </div>
        <select
          aria-label="Filter bid status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-44"
        >
          <option value="all">All Statuses</option>
          <option value="pending">Pending</option>
          <option value="countered">Countered</option>
          <option value="accepted">Accepted</option>
          <option value="rejected">Rejected</option>
          <option value="withdrawn">Withdrawn</option>
          <option value="expired">Expired</option>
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
            <span>Total bids: {total}</span>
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
        title={detail ? `Bid Negotiation — ${detail.bid.crop_name}` : ''}
        maxWidthClass="max-w-2xl"
      >
        {detail && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3 rounded-xl bg-offwhite p-3.5 sm:grid-cols-3">
              <div>
                <p className="text-slate-500">Buyer</p>
                <p className="font-bold text-forest-900">{detail.bid.buyer_name}</p>
              </div>
              <div>
                <p className="text-slate-500">Status</p>
                <p className="font-bold text-forest-900">{formatStatusLabel(detail.bid.status)}</p>
              </div>
              <div>
                <p className="text-slate-500">Linked Order</p>
                <p className="font-bold text-forest-900">{detail.order_number ?? 'Not converted'}</p>
              </div>
            </div>

            <div>
              <h3 className="mb-1.5 font-bold text-forest-900">
                Immutable Negotiation Trail ({detail.negotiations.length})
              </h3>
              <div className="space-y-1.5">
                {detail.negotiations.map((n) => (
                  <div key={n.id} className="rounded-lg bg-slate-50 px-3 py-2">
                    <p className="font-bold text-slate-800">
                      {n.action.toUpperCase()} by {n.sender_name} ({n.sender_role}) —{' '}
                      {n.proposed_quantity} @ {formatINR(Number(n.proposed_price_per_unit))}
                    </p>
                    {n.note && <p className="text-slate-600">{n.note}</p>}
                    <p className="text-[11px] text-slate-400">
                      {new Date(n.created_at).toLocaleString('en-IN')}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </Modal>
    </DashboardLayout>
  );
};
