import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw, RotateCcw } from 'lucide-react';
import {
  AdminPaymentDetail,
  AdminPaymentSummary,
  getAdminPaymentDetail,
  getAdminPayments,
  initiateAdminPaymentRefund,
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

export const AdminPaymentsPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();

  const [items, setItems] = useState<AdminPaymentSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [refundFilter, setRefundFilter] = useState('all');
  const [reconciliationOnly, setReconciliationOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [detail, setDetail] = useState<AdminPaymentDetail | null>(null);
  const [refundModal, setRefundModal] = useState<AdminPaymentDetail | null>(null);
  const [refundAmount, setRefundAmount] = useState('');
  const [refundReason, setRefundReason] = useState('');
  const [submittingRefund, setSubmittingRefund] = useState(false);

  const loadPayments = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getAdminPayments({
        search,
        status: statusFilter,
        refund_status: refundFilter,
        reconciliation_only: reconciliationOnly,
        page,
        page_size: 15,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load payment records.');
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, refundFilter, reconciliationOnly, page]);

  useEffect(() => {
    void loadPayments();
  }, [loadPayments]);

  const handleInspect = async (paymentId: string) => {
    try {
      setDetail(await getAdminPaymentDetail(paymentId));
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Load Failed',
        description: err instanceof ApiError ? err.message : 'Could not fetch payment detail.',
      });
    }
  };

  const handleRefundSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!refundModal || refundReason.trim().length < 3 || submittingRefund) return;
    setSubmittingRefund(true);
    try {
      const parsedAmount = refundAmount.trim() ? Number(refundAmount) : undefined;
      await initiateAdminPaymentRefund(refundModal.payment.id, {
        amount: parsedAmount,
        reason: refundReason.trim(),
      });
      showToast({
        type: 'success',
        title: 'Refund Submitted',
        description: `Refund initiated cleanly via Phase 8 gateway for ${refundModal.payment.payment_reference}.`,
      });
      setRefundModal(null);
      setRefundAmount('');
      setRefundReason('');
      await loadPayments();
      await handleInspect(refundModal.payment.id);
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Refund Failed',
        description: err instanceof ApiError ? err.message : 'Refund rejected by payment service.',
      });
    } finally {
      setSubmittingRefund(false);
    }
  };

  const columns: TableColumn<AdminPaymentSummary>[] = [
    {
      key: 'ref',
      header: 'Payment / Order',
      render: (row) => (
        <div>
          <p className="font-bold text-forest-900">{row.payment_reference}</p>
          <p className="text-xs text-slate-500">
            {row.order_number} • {row.buyer_name}
          </p>
        </div>
      ),
    },
    {
      key: 'amt',
      header: 'Amount / Refunded',
      align: 'right',
      render: (row) => (
        <div>
          <p className="font-bold text-forest-900">{formatINR(Number(row.amount))}</p>
          {Number(row.refunded_amount) > 0 && (
            <p className="text-[11px] text-amber-700">
              Refunded: {formatINR(Number(row.refunded_amount))}
            </p>
          )}
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Status & Reconciliation',
      render: (row) => (
        <div className="flex flex-wrap gap-1">
          <span
            className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(row.status)}`}
          >
            {formatStatusLabel(row.status)}
          </span>
          {row.needs_reconciliation && (
            <span className="inline-flex rounded-full border border-red-200 bg-red-50 px-2 py-0.5 text-[11px] font-bold text-red-700">
              Reconciliation Required
            </span>
          )}
        </div>
      ),
    },
    {
      key: 'date',
      header: 'Timestamp',
      render: (row) => new Date(row.captured_at ?? row.created_at).toLocaleDateString('en-IN'),
    },
    {
      key: 'action',
      header: 'Inspect',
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
        title={t.admin.paymentsTitle}
        subtitle={t.admin.paymentsSubtitle}
        actions={
          <button type="button" onClick={() => void loadPayments()} className="mm-btn-secondary">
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
            placeholder="PAY-, MM- or buyer..."
          />
        </div>
        <select
          aria-label="Filter payment status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-40"
        >
          <option value="all">Payment Status</option>
          <option value="created">Created</option>
          <option value="authorized">Authorized</option>
          <option value="captured">Captured</option>
          <option value="failed">Failed</option>
          <option value="refund_pending">Refund Pending</option>
          <option value="partially_refunded">Partially Refunded</option>
          <option value="refunded">Refunded</option>
        </select>
        <select
          aria-label="Filter refund status"
          value={refundFilter}
          onChange={(e) => {
            setRefundFilter(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-40"
        >
          <option value="all">Refund State</option>
          <option value="none">No Refunds</option>
          <option value="pending">Pending Refund</option>
          <option value="processed">Processed Refund</option>
          <option value="failed">Failed Refund</option>
        </select>
        <label className="flex cursor-pointer items-center gap-2 rounded-xl border border-red-200 bg-red-50/60 px-3 py-2 text-xs font-bold text-red-800">
          <input
            type="checkbox"
            checked={reconciliationOnly}
            onChange={(e) => {
              setReconciliationOnly(e.target.checked);
              setPage(1);
            }}
          />
          <span>{t.admin.reconciliationQueue}</span>
        </label>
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
            <span>Total payments: {total}</span>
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

      {/* Payment Inspection Modal */}
      <Modal
        isOpen={Boolean(detail)}
        onClose={() => setDetail(null)}
        title={detail ? `Payment Oversight — ${detail.payment.payment_reference}` : ''}
        maxWidthClass="max-w-2xl"
      >
        {detail && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3 rounded-xl bg-offwhite p-3.5 sm:grid-cols-4">
              <div>
                <p className="text-slate-500">Order</p>
                <p className="font-bold text-forest-900">
                  {detail.payment.order_number} ({formatStatusLabel(detail.payment.order_status)})
                </p>
              </div>
              <div>
                <p className="text-slate-500">Gateway</p>
                <p className="font-bold uppercase text-forest-900">
                  {detail.payment.provider} {detail.payment.payment_method ? `(${detail.payment.payment_method})` : ''}
                </p>
              </div>
              <div>
                <p className="text-slate-500">Signature Verified</p>
                <p className="font-bold text-forest-900">
                  {detail.payment.gateway_signature_verified ? 'Yes (HMAC-SHA256)' : 'No'}
                </p>
              </div>
              <div>
                <p className="text-slate-500">Reconciliation</p>
                <p className="font-bold text-forest-900">
                  {detail.payment.needs_reconciliation ? 'Flagged' : 'Clean'}
                </p>
              </div>
            </div>

            {detail.payment.reconciliation_reason && (
              <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-red-800">
                <strong>Reconciliation Detail:</strong> {detail.payment.reconciliation_reason}
              </div>
            )}

            {['captured', 'partially_refunded', 'refund_pending'].includes(detail.payment.status) && (
              <div className="flex justify-end">
                <button
                  type="button"
                  onClick={() => {
                    setRefundModal(detail);
                    setRefundAmount('');
                    setRefundReason('');
                  }}
                  className="mm-btn-primary text-xs"
                >
                  <RotateCcw className="h-4 w-4" />
                  <span>Initiate Audited Refund</span>
                </button>
              </div>
            )}

            <div>
              <h3 className="mb-1.5 font-bold text-forest-900">
                Refund History ({detail.refunds.length})
              </h3>
              {detail.refunds.length === 0 ? (
                <p className="text-slate-500">No refunds recorded.</p>
              ) : (
                <div className="space-y-1.5">
                  {detail.refunds.map((r) => (
                    <div key={r.id} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
                      <div>
                        <p className="font-bold text-slate-800">
                          {r.refund_reference} • {formatINR(Number(r.amount))}
                        </p>
                        {r.reason && <p className="text-slate-600">{r.reason}</p>}
                      </div>
                      <span className={`inline-flex rounded-full border px-2 py-0.5 font-bold ${getStatusBadgeStyle(r.status)}`}>
                        {formatStatusLabel(r.status)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div>
              <h3 className="mb-1.5 font-bold text-forest-900">
                Webhook Events ({detail.webhook_events.length})
              </h3>
              {detail.webhook_events.length === 0 ? (
                <p className="text-slate-500">No webhook deliveries matched this gateway attempt.</p>
              ) : (
                <div className="space-y-1.5">
                  {detail.webhook_events.map((w) => (
                    <div key={w.id} className="rounded-lg bg-slate-50 px-3 py-2">
                      <p className="font-bold text-slate-800">
                        {w.event_type} ({w.processing_status}) — Sig:{' '}
                        {w.signature_verified ? 'Verified' : 'Unverified'}
                      </p>
                      {w.outcome_note && <p className="text-slate-600">{w.outcome_note}</p>}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </Modal>

      {/* Refund Confirmation Modal */}
      <Modal
        isOpen={Boolean(refundModal)}
        onClose={() => setRefundModal(null)}
        title="Initiate Gateway Refund"
        maxWidthClass="max-w-md"
      >
        {refundModal && (
          <form onSubmit={(e) => void handleRefundSubmit(e)} className="space-y-4 text-xs">
            <p className="text-slate-700">
              Refund uses Phase 8 row-locked Razorpay refund service for{' '}
              <strong>{refundModal.payment.payment_reference}</strong> (Captured:{' '}
              {formatINR(Number(refundModal.payment.amount))}, Already refunded:{' '}
              {formatINR(Number(refundModal.payment.refunded_amount))}).
            </p>
            <div>
              <label htmlFor="refund-amount" className="mb-1 block font-bold text-slate-700">
                Partial Refund Amount INR (leave blank for full remaining balance)
              </label>
              <input
                id="refund-amount"
                type="number"
                min="1"
                step="0.01"
                value={refundAmount}
                onChange={(e) => setRefundAmount(e.target.value)}
                className="mm-input"
                placeholder="Optional partial amount"
              />
            </div>
            <div>
              <label htmlFor="refund-reason" className="mb-1 block font-bold text-slate-700">
                {t.admin.reasonLabel}
              </label>
              <textarea
                id="refund-reason"
                required
                minLength={3}
                rows={3}
                value={refundReason}
                onChange={(e) => setRefundReason(e.target.value)}
                className="mm-input"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setRefundModal(null)}
                className="mm-btn-secondary"
              >
                Cancel
              </button>
              <button type="submit" disabled={submittingRefund} className="mm-btn-primary">
                {submittingRefund ? 'Submitting...' : 'Submit Refund'}
              </button>
            </div>
          </form>
        )}
      </Modal>
    </DashboardLayout>
  );
};
