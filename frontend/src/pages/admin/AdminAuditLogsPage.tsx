import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { AdminAuditLogItem, getAdminAuditLogs } from '../../api/admin';
import { ApiError } from '../../api/client';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { DataTable, TableColumn } from '../../components/ui/DataTable';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { PageHeader } from '../../components/ui/PageHeader';
import { SearchBar } from '../../components/ui/SearchBar';
import { useLanguage } from '../../context/LanguageContext';
import { formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

export const AdminAuditLogsPage: React.FC = () => {
  const { t } = useLanguage();

  const [items, setItems] = useState<AdminAuditLogItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);

  const [search, setSearch] = useState('');
  const [targetType, setTargetType] = useState('all');
  const [outcome, setOutcome] = useState('all');
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadLogs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getAdminAuditLogs({
        search,
        target_type: targetType,
        outcome,
        from_date: fromDate || undefined,
        to_date: toDate || undefined,
        page,
        page_size: 20,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load audit logs.');
    } finally {
      setLoading(false);
    }
  }, [search, targetType, outcome, fromDate, toDate, page]);

  useEffect(() => {
    void loadLogs();
  }, [loadLogs]);

  const columns: TableColumn<AdminAuditLogItem>[] = [
    {
      key: 'action',
      header: 'Action & Admin',
      render: (row) => (
        <div>
          <p className="font-bold text-forest-900">{formatStatusLabel(row.action)}</p>
          <p className="text-xs text-slate-500">
            By {row.admin_name} • {row.target_type} ({row.target_id.slice(0, 8)}…)
          </p>
        </div>
      ),
    },
    {
      key: 'outcome',
      header: 'Outcome',
      render: (row) => (
        <span
          className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(row.outcome)}`}
        >
          {formatStatusLabel(row.outcome)}
        </span>
      ),
    },
    {
      key: 'req',
      header: 'Request ID',
      render: (row) => (
        <span className="font-mono text-xs text-slate-600">
          {row.request_id ? `${row.request_id.slice(0, 14)}…` : '-'}
        </span>
      ),
    },
    {
      key: 'meta',
      header: 'Sanitized Metadata',
      render: (row) => (
        <span className="line-clamp-2 max-w-xs font-mono text-[11px] text-slate-600">
          {JSON.stringify(row.details)}
        </span>
      ),
    },
    {
      key: 'time',
      header: 'Timestamp',
      render: (row) => new Date(row.created_at).toLocaleString('en-IN'),
    },
  ];

  return (
    <DashboardLayout role="admin">
      <PageHeader
        title={t.admin.auditLogsTitle}
        subtitle={t.admin.auditLogsSubtitle}
        actions={
          <button type="button" onClick={() => void loadLogs()} className="mm-btn-secondary">
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
            <span>{t.admin.refresh}</span>
          </button>
        }
      />

      <div className="mm-card mb-6 flex flex-wrap items-center gap-3 p-4">
        <div className="w-full sm:w-56">
          <SearchBar
            value={search}
            onChange={(val) => {
              setSearch(val);
              setPage(1);
            }}
            placeholder="Action, admin, request ID..."
          />
        </div>
        <select
          aria-label="Filter target entity"
          value={targetType}
          onChange={(e) => {
            setTargetType(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-40"
        >
          <option value="all">All Targets</option>
          <option value="user">User</option>
          <option value="farmer">Farmer</option>
          <option value="crop_listing">Crop Listing</option>
          <option value="transporter">Transporter</option>
          <option value="delivery">Delivery</option>
          <option value="payment">Payment</option>
          <option value="report">Report</option>
        </select>
        <select
          aria-label="Filter outcome"
          value={outcome}
          onChange={(e) => {
            setOutcome(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-36"
        >
          <option value="all">All Outcomes</option>
          <option value="success">Success</option>
          <option value="failure">Failure</option>
        </select>
        <input
          type="date"
          aria-label="From date"
          value={fromDate}
          onChange={(e) => {
            setFromDate(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-36"
        />
        <input
          type="date"
          aria-label="To date"
          value={toDate}
          onChange={(e) => {
            setToDate(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-36"
        />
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
            <span>Total audit entries: {total} (Append-only via API)</span>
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
    </DashboardLayout>
  );
};
