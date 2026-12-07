import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  RefreshCw,
  Truck,
} from 'lucide-react';
import { ApiError } from '../../api/client';
import {
  DeliverySummary,
  getTransporterDeliveries,
  TransporterAvailability,
  updateTransporterAvailability,
} from '../../api/logistics';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { EmptyState } from '../../components/ui/EmptyState';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { PageHeader } from '../../components/ui/PageHeader';
import { StatCard } from '../../components/ui/StatCard';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { getTransporterDeliveryDetailPath, ROUTES } from '../../routes/routeConfig';
import { formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

export const TransporterDashboardPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();

  const [items, setItems] = useState<DeliverySummary[]>([]);
  const [availability, setAvailability] = useState<TransporterAvailability>('available');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getTransporterDeliveries({ page_size: 50 });
      setItems(res.items);
      const firstTp = res.items.find((d) => d.transporter)?.transporter;
      if (firstTp) {
        setAvailability(firstTp.availability_status);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load transporter workspace.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleAvailability = async (next: TransporterAvailability) => {
    setAvailability(next);
    try {
      await updateTransporterAvailability(next);
      showToast({
        type: 'success',
        title: 'Availability Updated',
        description: formatStatusLabel(next),
      });
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Failed to Update Availability',
        description: err instanceof ApiError ? err.message : 'Error',
      });
    }
  };

  const pendingAckCount = items.filter(
    (d) =>
      ['assigned', 'pickup_scheduled', 'ready_for_pickup'].includes(d.status) &&
      !d.transporter_acknowledged_at
  ).length;
  const activeCount = items.filter((d) =>
    ['assigned', 'pickup_scheduled', 'ready_for_pickup', 'picked_up', 'in_transit', 'delivery_attempted', 'delivered'].includes(d.status)
  ).length;
  const completedCount = items.filter((d) => d.status === 'completed').length;
  const failedCount = items.filter((d) => d.status === 'failed').length;

  return (
    <DashboardLayout role="transporter">
      <PageHeader
        title={t.nav.transporterWorkspace}
        subtitle={t.logistics.subtitleTransporter}
        actions={
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select
              value={availability}
              onChange={(e) => void handleAvailability(e.target.value as TransporterAvailability)}
              className="mm-input py-1.5"
            >
              <option value="available">Available</option>
              <option value="busy">Busy</option>
              <option value="offline">Offline</option>
            </select>
            <Link to={ROUTES.TRANSPORTER.DELIVERIES} className="mm-btn-primary text-xs">
              <Truck className="h-4 w-4" />
              <span>{t.logistics.transporterTitle}</span>
            </Link>
          </div>
        }
      />

      {loading ? (
        <LoadingSpinner label={t.common.loadingData} />
      ) : error ? (
        <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
          <AlertCircle className="h-8 w-8 text-red-600" />
          <p className="mt-3 text-sm font-bold text-slate-900">{error}</p>
          <button type="button" onClick={() => void loadData()} className="mm-btn-primary mt-4">
            <RefreshCw className="h-4 w-4" />
            <span>{t.common.retry}</span>
          </button>
        </div>
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label="Pending Acknowledgement"
              value={pendingAckCount}
              icon={<Clock className="h-5 w-5" />}
              accent="gold"
              isDemo={false}
            />
            <StatCard
              label="Active Deliveries"
              value={activeCount}
              icon={<Truck className="h-5 w-5" />}
              accent="forest"
              isDemo={false}
            />
            <StatCard
              label="Completed Deliveries"
              value={completedCount}
              icon={<CheckCircle2 className="h-5 w-5" />}
              accent="leaf"
              isDemo={false}
            />
            <StatCard
              label="Failed Attempts"
              value={failedCount}
              icon={<AlertCircle className="h-5 w-5" />}
              accent="gold"
              isDemo={false}
            />
          </div>

          <div className="mm-card p-5">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-base font-extrabold text-forest-900">
                {t.logistics.transporterTitle}
              </h2>
              <Link to={ROUTES.TRANSPORTER.DELIVERIES} className="text-xs font-bold text-forest hover:underline">
                View All →
              </Link>
            </div>

            {items.length === 0 ? (
              <EmptyState
                title={t.logistics.transporterTitle}
                description={t.logistics.emptyTransporter}
              />
            ) : (
              <div className="space-y-3">
                {items.slice(0, 6).map((d) => (
                  <div
                    key={d.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-100 bg-offwhite/70 p-3.5 text-xs"
                  >
                    <div>
                      <p className="font-bold text-forest">
                        {d.delivery_reference} • {d.order_number}
                      </p>
                      <p className="mt-0.5 font-extrabold text-forest-900">
                        {d.crop_name} ({Number(d.quantity)} {d.unit})
                      </p>
                      <p className="text-slate-600">
                        {d.pickup_address_snapshot.district} →{' '}
                        {d.delivery_address_snapshot?.district ?? d.pickup_address_snapshot.district}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span
                        className={`inline-flex rounded-full border px-2.5 py-0.5 font-bold ${getStatusBadgeStyle(d.status)}`}
                      >
                        {formatStatusLabel(d.status)}
                      </span>
                      <Link
                        to={getTransporterDeliveryDetailPath(d.id)}
                        className="mm-btn-primary text-xs"
                      >
                        {t.logistics.viewDeliveryBtn}
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </DashboardLayout>
  );
};
