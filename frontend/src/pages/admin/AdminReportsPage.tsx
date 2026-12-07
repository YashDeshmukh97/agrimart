import React, { useCallback, useEffect, useState } from 'react';
import { Download, RefreshCw } from 'lucide-react';
import {
  AdminReportResult,
  AdminReportType,
  downloadAdminReportCsv,
  getAdminReport,
} from '../../api/admin';
import { ApiError } from '../../api/client';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { PageHeader } from '../../components/ui/PageHeader';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';

const REPORT_OPTIONS: Array<{ value: AdminReportType; label: string }> = [
  { value: 'users', label: 'User Registration Report' },
  { value: 'farmers', label: 'Farmer Activity Report' },
  { value: 'crops', label: 'Crop Inventory Report' },
  { value: 'orders', label: 'Order Activity Report' },
  { value: 'bids', label: 'Bid Activity Report' },
  { value: 'payments', label: 'Payment Status Report' },
  { value: 'refunds', label: 'Refund Report' },
  { value: 'deliveries', label: 'Delivery Performance Report' },
  { value: 'transporters', label: 'Transporter Activity Report' },
];

export const AdminReportsPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();

  const [reportType, setReportType] = useState<AdminReportType>('orders');
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');
  const [roleFilter, setRoleFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('');
  const [page, setPage] = useState(1);

  const [report, setReport] = useState<AdminReportResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadReport = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getAdminReport(reportType, {
        from_date: fromDate || undefined,
        to_date: toDate || undefined,
        role: reportType === 'users' && roleFilter !== 'all' ? roleFilter : undefined,
        status: statusFilter.trim() || undefined,
        page,
        page_size: 20,
      });
      setReport(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to generate report.');
    } finally {
      setLoading(false);
    }
  }, [reportType, fromDate, toDate, roleFilter, statusFilter, page]);

  useEffect(() => {
    void loadReport();
  }, [loadReport]);

  const handleExport = async () => {
    setExporting(true);
    try {
      await downloadAdminReportCsv(reportType, {
        from_date: fromDate || undefined,
        to_date: toDate || undefined,
        role: reportType === 'users' && roleFilter !== 'all' ? roleFilter : undefined,
        status: statusFilter.trim() || undefined,
      });
      showToast({
        type: 'success',
        title: 'CSV Downloaded',
        description: `Exported formula-safe ${reportType} report.`,
      });
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Export Failed',
        description: err instanceof ApiError ? err.message : 'Unable to export CSV.',
      });
    } finally {
      setExporting(false);
    }
  };

  return (
    <DashboardLayout role="admin">
      <PageHeader
        title={t.admin.reportsTitle}
        subtitle={t.admin.reportsSubtitle}
        actions={
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => void loadReport()} className="mm-btn-secondary">
              <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
              <span>{t.admin.refresh}</span>
            </button>
            <button
              type="button"
              onClick={() => void handleExport()}
              disabled={exporting}
              className="mm-btn-primary"
            >
              <Download className="h-4 w-4" />
              <span>{exporting ? 'Exporting...' : t.admin.exportCsv}</span>
            </button>
          </div>
        }
      />

      <div className="mm-card mb-6 flex flex-wrap items-center gap-3 p-4">
        <select
          aria-label="Select report type"
          value={reportType}
          onChange={(e) => {
            setReportType(e.target.value as AdminReportType);
            setPage(1);
          }}
          className="mm-input sm:w-64"
        >
          {REPORT_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
        {reportType === 'users' && (
          <select
            aria-label="Report user role filter"
            value={roleFilter}
            onChange={(e) => {
              setRoleFilter(e.target.value);
              setPage(1);
            }}
            className="mm-input sm:w-40"
          >
            <option value="all">All Roles</option>
            <option value="farmer">Farmer</option>
            <option value="buyer">Buyer</option>
            <option value="transporter">Transporter</option>
            <option value="admin">Admin</option>
          </select>
        )}
        <input
          type="text"
          aria-label="Status filter"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          placeholder="Optional status filter..."
          className="mm-input sm:w-44"
        />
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
      ) : !report || report.rows.length === 0 ? (
        <div className="mm-card p-8 text-center text-sm text-slate-500">{t.admin.empty}</div>
      ) : (
        <div className="space-y-4">
          <div className="mm-card overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-xs">
              <thead className="bg-offwhite">
                <tr>
                  {report.columns.map((col) => (
                    <th
                      key={col}
                      className="whitespace-nowrap px-4 py-3 text-left font-bold uppercase tracking-wider text-forest-900"
                    >
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {report.rows.map((row, idx) => (
                  <tr key={idx} className="hover:bg-offwhite/50">
                    {report.columns.map((col) => (
                      <td key={col} className="whitespace-nowrap px-4 py-2.5 text-slate-700">
                        {String(row[col] ?? '')}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
            <span>
              Total rows: {report.total} • Generated:{' '}
              {new Date(report.generated_at).toLocaleString('en-IN')}
            </span>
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
                {t.admin.pageOf} {report.page} / {report.total_pages}
              </span>
              <button
                type="button"
                disabled={page >= report.total_pages}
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
