import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import {
  AdminOrderDetail,
  AdminOrderSummary,
  getAdminOrderDetail,
  getAdminOrders,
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

export const AdminOrdersPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();

  const [items, setItems] = useState<AdminOrderSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [paymentStatus, setPaymentStatus] = useState('all');
  const [deliveryMethod, setDeliveryMethod] = useState('all');
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [detail, setDetail] = useState<AdminOrderDetail | null>(null);

  const loadOrders = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getAdminOrders({
        search,
        status: statusFilter,
        payment_status: paymentStatus,
        delivery_method: deliveryMethod,
        from_date: fromDate || undefined,
        to_date: toDate || undefined,
        page,
        page_size: 15,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load orders.');
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, paymentStatus, deliveryMethod, fromDate, toDate, page]);

  useEffect(() => {
    void loadOrders();
  }, [loadOrders]);

  const handleInspect = async (orderId: string) => {
    try {
      setDetail(await getAdminOrderDetail(orderId));
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Load Failed',
        description: err instanceof ApiError ? err.message : 'Could not fetch order history.',
      });
    }
  };

  const columns: TableColumn<AdminOrderSummary>[] = [
    {
      key: 'num',
      header: 'Order #',
      render: (row) => (
        <div>
          <p className="font-bold text-forest-900">{row.order_number}</p>
          <p className="text-xs text-slate-500">
            {row.crop_name} • {row.quantity} {row.unit}
          </p>
        </div>
      ),
    },
    {
      key: 'parties',
      header: 'Buyer → Farmer',
      render: (row) => `${row.buyer_name} → ${row.farmer_name ?? '-'}`,
    },
    {
      key: 'amount',
      header: 'Total Value',
      align: 'right',
      render: (row) => formatINR(Number(row.total_amount)),
    },
    {
      key: 'status',
      header: 'Order / Payment / Delivery',
      render: (row) => (
        <div className="flex flex-wrap gap-1">
          <span className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(row.status)}`}>
            {formatStatusLabel(row.status)}
          </span>
          <span className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(row.payment_status)}`}>
            Pay: {formatStatusLabel(row.payment_status)}
          </span>
          {row.delivery_status && (
            <span className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(row.delivery_status)}`}>
              Del: {formatStatusLabel(row.delivery_status)}
            </span>
          )}
        </div>
      ),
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
        title={t.admin.ordersTitle}
        subtitle={t.admin.ordersSubtitle}
        actions={
          <button type="button" onClick={() => void loadOrders()} className="mm-btn-secondary">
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
            placeholder="MM- order # or crop..."
          />
        </div>
        <select
          aria-label="Filter order status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-36"
        >
          <option value="all">Order Status</option>
          <option value="placed">Placed</option>
          <option value="confirmed">Confirmed</option>
          <option value="ready_for_pickup">Ready for Pickup</option>
          <option value="dispatched">Dispatched</option>
          <option value="delivered">Delivered</option>
          <option value="completed">Completed</option>
          <option value="cancelled">Cancelled</option>
        </select>
        <select
          aria-label="Filter payment status"
          value={paymentStatus}
          onChange={(e) => {
            setPaymentStatus(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-40"
        >
          <option value="all">Payment Status</option>
          <option value="pending">Pending</option>
          <option value="paid">Paid</option>
          <option value="failed">Failed</option>
          <option value="refund_pending">Refund Pending</option>
          <option value="refunded">Refunded</option>
          <option value="reconciliation_required">Reconciliation</option>
        </select>
        <select
          aria-label="Filter delivery method"
          value={deliveryMethod}
          onChange={(e) => {
            setDeliveryMethod(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-40"
        >
          <option value="all">Delivery Mode</option>
          <option value="buyer_pickup">Buyer Pickup</option>
          <option value="transporter_delivery">Transporter</option>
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
            <span>Total orders: {total}</span>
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
        title={detail ? `Order Monitoring — ${detail.order.order_number}` : ''}
        maxWidthClass="max-w-2xl"
      >
        {detail && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3 rounded-xl bg-offwhite p-3.5 sm:grid-cols-3">
              <div>
                <p className="text-slate-500">Inventory Flags</p>
                <p className="font-bold text-forest-900">
                  Deducted: {String(detail.inventory_deducted)} • Restored:{' '}
                  {String(detail.inventory_restored)}
                </p>
              </div>
              <div>
                <p className="text-slate-500">Agreed Rate</p>
                <p className="font-bold text-forest-900">
                  {formatINR(Number(detail.order.agreed_price_per_unit))} / {detail.order.unit}
                </p>
              </div>
              <div>
                <p className="text-slate-500">Delivery Ref</p>
                <p className="font-bold text-forest-900">{detail.order.delivery_reference ?? 'Not created'}</p>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 p-3">
              <p className="font-bold text-slate-500">Order Destination Snapshot</p>
              <p className="mt-0.5 text-slate-800">
                {detail.delivery_address}, {detail.delivery_district}, {detail.delivery_state}
              </p>
            </div>

            <div>
              <h3 className="mb-1.5 font-bold text-forest-900">Append-Only Order History</h3>
              <div className="space-y-1.5">
                {detail.history.map((h) => (
                  <div key={h.id} className="rounded-lg bg-slate-50 px-3 py-2">
                    <p className="font-bold text-slate-800">
                      {h.previous_status ? `${h.previous_status} → ` : ''}
                      {h.new_status} ({h.action} by {h.actor_name})
                    </p>
                    {h.note && <p className="text-slate-600">{h.note}</p>}
                    <p className="text-[11px] text-slate-400">
                      {new Date(h.created_at).toLocaleString('en-IN')}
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
