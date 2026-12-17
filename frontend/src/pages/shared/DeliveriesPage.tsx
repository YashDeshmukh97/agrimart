import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertCircle, MapPin, RefreshCw, Truck } from 'lucide-react';
import { ApiError } from '../../api/client';
import {
  DeliverySummary,
  getFarmerDeliveries,
  getMyBuyerDeliveries,
  getTransporterDeliveries,
  TransporterAvailability,
  updateTransporterAvailability,
} from '../../api/logistics';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { OrderDeliveryStepper } from '../../components/orders/OrderDeliveryStepper';
import { EmptyState } from '../../components/ui/EmptyState';
import { FilterPanel } from '../../components/ui/FilterPanel';
import { LiveSyncPill } from '../../components/ui/LiveSyncPill';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { PageHeader } from '../../components/ui/PageHeader';
import { SearchBar } from '../../components/ui/SearchBar';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { useLivePolling } from '../../hooks/useLivePolling';
import {
  getBuyerDeliveryDetailPath,
  getFarmerDeliveryDetailPath,
  getTransporterDeliveryDetailPath,
  ROUTES,
} from '../../routes/routeConfig';
import { formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

interface DeliveriesPageProps {
  role: 'buyer' | 'farmer' | 'transporter';
}

export const DeliveriesPage: React.FC<DeliveriesPageProps> = ({ role }) => {
  const { t } = useLanguage();
  const { showToast } = useToast();

  const [deliveries, setDeliveries] = useState<DeliverySummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [availability, setAvailability] = useState<TransporterAvailability>('available');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDeliveries = useCallback(async (silent = false) => {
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
        role === 'buyer'
          ? await getMyBuyerDeliveries(params)
          : role === 'farmer'
            ? await getFarmerDeliveries(params)
            : await getTransporterDeliveries(params);
      setDeliveries(res.items);
      setTotal(res.total);
      setTotalPages(Math.max(1, res.total_pages));
      if (role === 'transporter') {
        const firstTp = res.items.find((d) => d.transporter)?.transporter;
        if (firstTp) {
          setAvailability(firstTp.availability_status);
        }
      }
    } catch (err) {
      if (!silent) {
        setError(err instanceof ApiError ? err.message : 'Unable to load deliveries.');
      }
    } finally {
      if (!silent) {
        setLoading(false);
      }
    }
  }, [page, role, search, statusFilter]);

  const { lastUpdatedAt, isSyncing, markSynced } = useLivePolling(
    () => loadDeliveries(true),
    { intervalMs: 20000, enabled: true }
  );

  useEffect(() => {
    void loadDeliveries(false).then(() => markSynced());
  }, [loadDeliveries, markSynced]);

  const handleAvailabilityChange = async (next: TransporterAvailability) => {
    const prevAvailability = availability;
    setAvailability(next);
    try {
      await updateTransporterAvailability(next);
      showToast({
        type: 'success',
        title: 'Availability Updated',
        description: `Status is now ${formatStatusLabel(next)}.`,
      });
    } catch (err) {
      setAvailability(prevAvailability);
      showToast({
        type: 'error',
        title: 'Update Failed',
        description: err instanceof ApiError ? err.message : 'Could not update availability.',
      });
    }
  };

  const detailPathFor = (id: string): string => {
    if (role === 'buyer') return getBuyerDeliveryDetailPath(id);
    if (role === 'farmer') return getFarmerDeliveryDetailPath(id);
    return getTransporterDeliveryDetailPath(id);
  };

  const title =
    role === 'buyer'
      ? t.logistics.buyerTitle
      : role === 'farmer'
        ? t.logistics.farmerTitle
        : t.logistics.transporterTitle;

  const subtitle =
    role === 'buyer'
      ? t.logistics.subtitleBuyer
      : role === 'farmer'
        ? t.logistics.subtitleFarmer
        : t.logistics.subtitleTransporter;

  const emptyDesc =
    role === 'buyer'
      ? t.logistics.emptyBuyer
      : role === 'farmer'
        ? t.logistics.emptyFarmer
        : t.logistics.emptyTransporter;

  return (
    <DashboardLayout role={role}>
      <PageHeader
        title={title}
        subtitle={subtitle}
        actions={
          role === 'transporter' ? (
            <div className="flex items-center gap-2 text-xs">
              <span className="font-bold text-slate-600">{t.logistics.availabilityLabel}:</span>
              <select
                value={availability}
                onChange={(e) =>
                  void handleAvailabilityChange(e.target.value as TransporterAvailability)
                }
                className="mm-input py-1.5"
              >
                <option value="available">Available</option>
                <option value="busy">Busy</option>
                <option value="offline">Offline</option>
              </select>
            </div>
          ) : (
            <Link
              to={role === 'buyer' ? ROUTES.BUYER.ORDERS : ROUTES.FARMER.ORDERS}
              className="mm-btn-secondary text-xs"
            >
              <span>{t.orders.viewAllOrders}</span>
            </Link>
          )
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
              placeholder={t.logistics.searchPlaceholder}
            />
          </div>
          <div className="flex items-center gap-3">
            <LiveSyncPill lastUpdatedAt={lastUpdatedAt} isSyncing={isSyncing} />
            <p className="text-xs font-semibold text-slate-600">
              {deliveries.length} / {total}
            </p>
          </div>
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
                { label: t.logistics.allStatuses, value: 'all' },
                { label: t.logistics.statusRequested, value: 'requested' },
                { label: t.logistics.statusAwaitingTransporter, value: 'awaiting_transporter' },
                { label: t.logistics.statusAssigned, value: 'assigned' },
                { label: t.logistics.statusPickupScheduled, value: 'pickup_scheduled' },
                { label: t.logistics.statusReadyForPickup, value: 'ready_for_pickup' },
                { label: t.logistics.statusPickedUp, value: 'picked_up' },
                { label: t.logistics.statusInTransit, value: 'in_transit' },
                { label: t.logistics.statusDeliveryAttempted, value: 'delivery_attempted' },
                { label: t.logistics.statusDelivered, value: 'delivered' },
                { label: t.logistics.statusCompleted, value: 'completed' },
                { label: t.logistics.statusFailed, value: 'failed' },
                { label: t.logistics.statusCancelled, value: 'cancelled' },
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
            <button type="button" onClick={() => void loadDeliveries()} className="mm-btn-primary mt-4">
              <RefreshCw className="h-4 w-4" />
              <span>{t.common.retry}</span>
            </button>
          </div>
        ) : deliveries.length === 0 ? (
          <EmptyState title={title} description={emptyDesc} />
        ) : (
          <>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
              {deliveries.map((del) => (
                <div
                  key={del.id}
                  className="mm-card flex flex-col justify-between p-4 transition hover:shadow-elevated"
                >
                  <div className="space-y-3 text-xs">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="font-bold uppercase tracking-wide text-forest">
                          {del.delivery_reference}
                        </p>
                        <h2 className="mt-0.5 text-base font-extrabold text-forest-900">
                          {del.crop_name} ({Number(del.quantity)} {del.unit})
                        </h2>
                        <p className="text-slate-600">{del.order_number}</p>
                      </div>
                      <span
                        className={`inline-flex rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(del.status)}`}
                      >
                        {formatStatusLabel(del.status)}
                      </span>
                    </div>

                    <div className="rounded-xl bg-offwhite p-3 space-y-1.5">
                      <p className="font-bold text-slate-700">
                        {del.delivery_method === 'buyer_pickup'
                          ? t.logistics.methodBuyerPickup
                          : t.logistics.methodTransporterDelivery}
                      </p>
                      <p className="flex items-center gap-1.5 text-slate-600">
                        <MapPin className="h-3.5 w-3.5 text-forest" />
                        <span>
                          {del.pickup_address_snapshot.district} →{' '}
                          {del.delivery_address_snapshot?.district ?? del.pickup_address_snapshot.district}
                        </span>
                      </p>
                      {del.transporter && (
                        <p className="text-slate-700">
                          {del.transporter.display_name} ({del.transporter.vehicle_registration_ref})
                        </p>
                      )}
                      {del.scheduled_pickup_at && (
                        <p className="text-slate-500">
                          Pickup: {new Date(del.scheduled_pickup_at).toLocaleString('en-IN')}
                        </p>
                      )}
                    </div>

                    <div className="rounded-xl border border-forest-100 bg-white px-2.5 py-2">
                      <OrderDeliveryStepper
                        deliveryStatus={del.status}
                        hasTransporter={Boolean(del.transporter)}
                        paymentStatus="paid"
                        compact
                      />
                    </div>
                  </div>

                  <div className="mt-4 pt-3 border-t border-slate-100">
                    <Link to={detailPathFor(del.id)} className="mm-btn-primary w-full text-xs">
                      <Truck className="h-3.5 w-3.5" />
                      <span>{t.logistics.viewDeliveryBtn}</span>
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
