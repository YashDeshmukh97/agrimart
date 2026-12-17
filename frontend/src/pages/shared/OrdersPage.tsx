import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertCircle, Gavel, PackageCheck, RefreshCw } from 'lucide-react';
import { ApiError } from '../../api/client';
import {
  getFarmerOrders,
  getMyBuyerOrders,
  OrderSummary,
} from '../../api/orders';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { getLocalizedOrderPaymentLabel } from '../../components/payments/OrderPaymentPanel';
import { OrderDeliveryStepper } from '../../components/orders/OrderDeliveryStepper';
import { CropImage } from '../../components/ui/CropImage';
import { EmptyState } from '../../components/ui/EmptyState';
import { FilterPanel } from '../../components/ui/FilterPanel';
import { LiveSyncPill } from '../../components/ui/LiveSyncPill';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { PageHeader } from '../../components/ui/PageHeader';
import { SearchBar } from '../../components/ui/SearchBar';
import { useLanguage } from '../../context/LanguageContext';
import { useLivePolling } from '../../hooks/useLivePolling';
import {
  getBuyerOrderDetailPath,
  getFarmerOrderDetailPath,
  ROUTES,
} from '../../routes/routeConfig';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

interface OrdersPageProps {
  role: 'farmer' | 'buyer';
}

export const OrdersPage: React.FC<OrdersPageProps> = ({ role }) => {
  const { t } = useLanguage();

  const [orders, setOrders] = useState<OrderSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadOrders = useCallback(async (silent = false) => {
    if (!silent) {
      setLoading(true);
      setError(null);
    }
    try {
      const params = {
        status: statusFilter !== 'all' ? statusFilter : undefined,
        search: search.trim() || undefined,
        page,
        page_size: 12,
      };
      const res =
        role === 'buyer' ? await getMyBuyerOrders(params) : await getFarmerOrders(params);
      setOrders(res.items);
      setTotal(res.total);
      setTotalPages(Math.max(1, res.total_pages));
    } catch (err) {
      if (!silent) {
        setError(err instanceof ApiError ? err.message : t.orders.loadError);
      }
    } finally {
      if (!silent) {
        setLoading(false);
      }
    }
  }, [page, role, search, statusFilter, t.orders.loadError]);

  const { lastUpdatedAt, isSyncing, markSynced } = useLivePolling(
    () => loadOrders(true),
    { intervalMs: 20000, enabled: true }
  );

  useEffect(() => {
    void loadOrders(false).then(() => markSynced());
  }, [loadOrders, markSynced]);

  const statusLabel = (status: string): string => {
    switch (status) {
      case 'placed':
        return t.orders.statusPlaced;
      case 'confirmed':
        return t.orders.statusConfirmed;
      case 'processing':
        return t.orders.statusProcessing;
      case 'ready_for_pickup':
        return t.orders.statusReadyForPickup;
      case 'dispatched':
        return t.orders.statusDispatched;
      case 'delivered':
        return t.orders.statusDelivered;
      case 'completed':
        return t.orders.statusCompleted;
      case 'cancelled':
        return t.orders.statusCancelled;
      default:
        return formatStatusLabel(status);
    }
  };

  return (
    <DashboardLayout role={role}>
      <PageHeader
        title={role === 'buyer' ? t.orders.buyerTitle : t.orders.farmerTitle}
        subtitle={role === 'buyer' ? t.orders.buyerSubtitle : t.orders.farmerSubtitle}
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            <LiveSyncPill lastUpdatedAt={lastUpdatedAt} isSyncing={isSyncing} />
            <Link
              to={role === 'buyer' ? ROUTES.BUYER.BIDS : ROUTES.FARMER.BIDS}
              className="mm-btn-secondary text-xs"
            >
              <Gavel className="h-4 w-4" />
              <span>{role === 'buyer' ? t.bidding.myBidsTitle : t.bidding.farmerBidsTitle}</span>
            </Link>
          </div>
        }
      />

      <div className="space-y-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="w-full sm:max-w-sm">
            <SearchBar
              value={search}
              onChange={(val) => {
                setSearch(val);
                setPage(1);
              }}
              placeholder={t.orders.searchPlaceholder}
            />
          </div>
          <p className="text-xs font-semibold text-slate-600">
            {t.orders.showingResults} {orders.length} / {total} {t.orders.ordersUnit}
          </p>
        </div>

        <FilterPanel
          onReset={() => {
            setSearch('');
            setStatusFilter('all');
            setPage(1);
          }}
          fields={[
            {
              key: 'status',
              label: 'Status',
              value: statusFilter,
              onChange: (val) => {
                setStatusFilter(val);
                setPage(1);
              },
              options: [
                { label: t.orders.allStatuses, value: 'all' },
                { label: t.orders.statusPlaced, value: 'placed' },
                { label: t.orders.statusConfirmed, value: 'confirmed' },
                { label: t.orders.statusProcessing, value: 'processing' },
                { label: t.orders.statusReadyForPickup, value: 'ready_for_pickup' },
                { label: t.orders.statusDispatched, value: 'dispatched' },
                { label: t.orders.statusDelivered, value: 'delivered' },
                { label: t.orders.statusCompleted, value: 'completed' },
                { label: t.orders.statusCancelled, value: 'cancelled' },
              ],
            },
          ]}
        />

        {loading ? (
          <LoadingSpinner label={t.common.loadingData} />
        ) : error ? (
          <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
            <AlertCircle className="h-8 w-8 text-red-600" />
            <p className="mt-3 text-sm font-bold text-slate-900">{error}</p>
            <button type="button" onClick={() => void loadOrders()} className="mm-btn-primary mt-4">
              <RefreshCw className="h-4 w-4" />
              <span>{t.common.retry}</span>
            </button>
          </div>
        ) : orders.length === 0 ? (
          <EmptyState
            title={role === 'buyer' ? t.orders.emptyBuyerTitle : t.orders.emptyFarmerTitle}
            description={role === 'buyer' ? t.orders.emptyBuyerDesc : t.orders.emptyFarmerDesc}
            action={
              <Link
                to={role === 'buyer' ? ROUTES.BUYER.BIDS : ROUTES.FARMER.BIDS}
                className="mm-btn-primary"
              >
                <Gavel className="h-4 w-4" />
                <span>{role === 'buyer' ? t.bidding.myBidsTitle : t.bidding.farmerBidsTitle}</span>
              </Link>
            }
          />
        ) : (
          <>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
              {orders.map((order) => (
                <div
                  key={order.id}
                  className="mm-card flex flex-col justify-between overflow-hidden transition hover:shadow-elevated"
                >
                  <div>
                    <div className="relative">
                      <CropImage
                        src={order.crop_image_urls[0]}
                        alt={order.crop_name}
                        category={order.crop_category ?? undefined}
                        className="h-36 w-full"
                      />
                      <span
                        className={`absolute right-3 top-3 inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(order.status)}`}
                      >
                        {statusLabel(order.status)}
                      </span>
                    </div>

                    <div className="p-4">
                      <p className="text-[11px] font-bold uppercase tracking-wide text-forest">
                        {order.order_number}
                      </p>
                      <h2 className="mt-1 text-base font-extrabold text-forest-900">
                        {order.crop_name}
                        {order.crop_variety ? ` (${order.crop_variety})` : ''}
                      </h2>
                      <p className="mt-0.5 text-xs text-slate-600">
                        {role === 'buyer'
                          ? `${order.farmer?.display_name ?? 'Verified Farmer'}${order.farmer?.district ? ` • ${order.farmer.district}` : ''}`
                          : `${order.buyer.display_name}${order.buyer.business_name ? ` (${order.buyer.business_name})` : ''}`}
                      </p>

                      <div className="mt-3 grid grid-cols-2 gap-2 rounded-xl bg-offwhite p-3 text-xs">
                        <div>
                          <p className="text-slate-500">{t.orders.agreedPriceLabel}</p>
                          <p className="font-extrabold text-forest">
                            {formatINR(Number(order.agreed_price_per_unit))}/{order.unit}
                          </p>
                        </div>
                        <div>
                          <p className="text-slate-500">{t.orders.quantityLabel}</p>
                          <p className="font-bold text-slate-800">
                            {Number(order.quantity)} {order.unit}
                          </p>
                        </div>
                        <div>
                          <p className="text-slate-500">{t.orders.totalAmountLabel}</p>
                          <p className="font-extrabold text-forest-900">
                            {formatINR(Number(order.total_amount))}
                          </p>
                        </div>
                        <div>
                          <p className="text-slate-500">{t.orders.paymentStatusLabel}</p>
                          <span
                            className={`mt-0.5 inline-flex rounded-full border px-2 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(order.payment_status)}`}
                          >
                            {getLocalizedOrderPaymentLabel(
                              order.payment_status,
                              t.payments,
                              t.orders.paymentNotIntegrated
                            )}
                          </span>
                        </div>
                      </div>
                      <div className="mt-3 rounded-xl border border-forest-100 bg-white px-2.5 py-2">
                        <OrderDeliveryStepper
                          orderStatus={order.status}
                          paymentStatus={order.payment_status}
                          compact
                        />
                      </div>
                    </div>
                  </div>

                  <div className="border-t border-slate-100 bg-offwhite/60 px-4 py-3">
                    <Link
                      to={
                        role === 'buyer'
                          ? getBuyerOrderDetailPath(order.id)
                          : getFarmerOrderDetailPath(order.id)
                      }
                      className="mm-btn-primary w-full text-xs"
                    >
                      <PackageCheck className="h-3.5 w-3.5" />
                      <span>{t.orders.viewOrderBtn}</span>
                    </Link>
                  </div>
                </div>
              ))}
            </div>

            {totalPages > 1 && (
              <div className="flex items-center justify-between rounded-2xl border border-forest-100 bg-white px-4 py-3 text-xs font-semibold text-slate-600">
                <span>
                  {t.orders.pageOf} {page} / {totalPages} ({total})
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="rounded-xl border border-forest-200 px-3 py-1.5 font-bold text-forest disabled:opacity-40"
                  >
                    {t.orders.previousPage}
                  </button>
                  <button
                    type="button"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    className="rounded-xl border border-forest-200 px-3 py-1.5 font-bold text-forest disabled:opacity-40"
                  >
                    {t.orders.nextPage}
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </DashboardLayout>
  );
};
