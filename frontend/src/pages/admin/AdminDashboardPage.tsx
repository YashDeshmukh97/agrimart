import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  BarChart3,
  CreditCard,
  Gavel,
  PackageCheck,
  RefreshCw,
  ScrollText,
  ShieldCheck,
  Sprout,
  Truck,
  UserCheck,
  Users,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AdminAnalyticsData,
  AdminDashboardKPIs,
  getAdminAnalytics,
  getAdminDashboard,
} from '../../api/admin';
import { ApiError } from '../../api/client';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { PageHeader } from '../../components/ui/PageHeader';
import { DashboardSkeleton } from '../../components/ui/Skeleton';
import { StatCard } from '../../components/ui/StatCard';
import { useLanguage } from '../../context/LanguageContext';
import { ROUTES } from '../../routes/routeConfig';
import { formatINR, formatStatusLabel } from '../../utils/formatters';

export const AdminDashboardPage: React.FC = () => {
  const { t } = useLanguage();
  const [kpis, setKpis] = useState<AdminDashboardKPIs | null>(null);
  const [analytics, setAnalytics] = useState<AdminAnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [kpiRes, anRes] = await Promise.all([
        getAdminDashboard(),
        getAdminAnalytics(30),
      ]);
      setKpis(kpiRes);
      setAnalytics(anRes);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load admin dashboard metrics.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  return (
    <DashboardLayout role="admin">
      <PageHeader
        title={t.admin.overviewTitle}
        subtitle={t.admin.overviewSubtitle}
        actions={
          <>
            <button
              type="button"
              onClick={() => void loadData()}
              className="mm-btn-secondary"
              disabled={loading}
            >
              <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
              <span>{t.admin.refresh}</span>
            </button>
            <Link to={ROUTES.ADMIN.REPORTS} className="mm-btn-secondary">
              <ScrollText className="h-4 w-4" />
              <span>{t.nav.adminReports}</span>
            </Link>
            <Link to={ROUTES.ADMIN.ANALYTICS} className="mm-btn-primary">
              <BarChart3 className="h-4 w-4" />
              <span>{t.nav.analytics}</span>
            </Link>
          </>
        }
      />

      {loading ? (
        <DashboardSkeleton />
      ) : error || !kpis ? (
        <div className="mm-card border-red-200 bg-red-50 p-6 text-sm text-red-700">
          {error ?? 'Failed to load metrics.'}
        </div>
      ) : (
        <div className="space-y-6">
          <div className="rounded-xl border border-forest-200 bg-forest-50 px-4 py-3 text-xs text-forest-900">
            <strong>Financial Scope Notice:</strong> {t.admin.noRevenueDisclaimer}
          </div>

          {(kpis.pending_farmer_verification +
            kpis.pending_transporter_verification +
            kpis.pending_moderation_cases +
            kpis.reconciliation_required_payments +
            kpis.failed_deliveries +
            kpis.pending_refunds >
            0) && (
            <section
              aria-label={t.phaseC.adminNeedsAttention}
              className="mm-card mm-animate-fade-up border-gold-300 bg-gold-50/60 p-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2 text-sm font-extrabold text-forest-900">
                  <AlertTriangle className="h-4 w-4 text-gold-700" />
                  <span>{t.phaseC.adminNeedsAttention}</span>
                </div>
                <div className="flex flex-wrap gap-2">
                  {kpis.pending_farmer_verification > 0 && (
                    <Link
                      to={ROUTES.ADMIN.FARMERS}
                      className="rounded-xl border border-gold-300 bg-white px-3 py-1.5 text-xs font-bold text-forest-900 transition hover:bg-gold-100"
                    >
                      {t.phaseC.adminReviewFarmers} ({kpis.pending_farmer_verification})
                    </Link>
                  )}
                  {kpis.pending_moderation_cases > 0 && (
                    <Link
                      to={ROUTES.ADMIN.CROPS}
                      className="rounded-xl border border-gold-300 bg-white px-3 py-1.5 text-xs font-bold text-forest-900 transition hover:bg-gold-100"
                    >
                      {t.phaseC.adminReviewCrops} ({kpis.pending_moderation_cases})
                    </Link>
                  )}
                  {(kpis.reconciliation_required_payments > 0 || kpis.pending_refunds > 0) && (
                    <Link
                      to={ROUTES.ADMIN.PAYMENTS}
                      className="rounded-xl border border-red-200 bg-white px-3 py-1.5 text-xs font-bold text-red-700 transition hover:bg-red-50"
                    >
                      {t.phaseC.adminReviewPayments} (
                      {kpis.reconciliation_required_payments + kpis.pending_refunds})
                    </Link>
                  )}
                  {kpis.failed_deliveries > 0 && (
                    <Link
                      to={ROUTES.ADMIN.LOGISTICS}
                      className="rounded-xl border border-red-200 bg-white px-3 py-1.5 text-xs font-bold text-red-700 transition hover:bg-red-50"
                    >
                      {t.phaseC.adminReviewLogistics} ({kpis.failed_deliveries})
                    </Link>
                  )}
                </div>
              </div>
            </section>
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              label="Total Users"
              value={kpis.total_users}
              helperText={`${kpis.active_farmers} Farmers • ${kpis.active_buyers} Buyers • ${kpis.active_transporters} Transporters`}
              icon={<Users className="h-5 w-5" />}
              isDemo={false}
            />
            <StatCard
              label="Pending Verifications"
              value={kpis.pending_farmer_verification + kpis.pending_transporter_verification}
              helperText={`${kpis.pending_farmer_verification} Farmers • ${kpis.pending_transporter_verification} Transporters`}
              icon={<UserCheck className="h-5 w-5" />}
              accent="gold"
              isDemo={false}
            />
            <StatCard
              label="Crop Listings"
              value={`${kpis.active_crop_listings} / ${kpis.total_crop_listings}`}
              helperText={`${kpis.pending_moderation_cases} pending moderation cases`}
              icon={<Sprout className="h-5 w-5" />}
              isDemo={false}
            />
            <StatCard
              label="Orders Overview"
              value={kpis.total_orders}
              helperText={`${kpis.orders_awaiting_fulfilment} awaiting • ${kpis.completed_orders} completed • ${kpis.cancelled_orders} cancelled`}
              icon={<PackageCheck className="h-5 w-5" />}
              isDemo={false}
            />
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              label="Bids"
              value={`${kpis.accepted_bids} / ${kpis.total_bids}`}
              helperText="Accepted / Total bids"
              icon={<Gavel className="h-5 w-5" />}
              isDemo={false}
            />
            <StatCard
              label="Deliveries"
              value={kpis.total_deliveries}
              helperText={`${kpis.deliveries_in_transit} in transit • ${kpis.completed_deliveries} done • ${kpis.failed_deliveries} failed`}
              icon={<Truck className="h-5 w-5" />}
              isDemo={false}
            />
            <StatCard
              label="Gateway Payments"
              value={`${kpis.captured_payments} / ${kpis.total_payments}`}
              helperText={`Captured: ${formatINR(Number(kpis.captured_payment_value))}`}
              icon={<CreditCard className="h-5 w-5" />}
              isDemo={false}
            />
            <StatCard
              label="Refunds & Reconciliation"
              value={kpis.reconciliation_required_payments}
              helperText={`${kpis.pending_refunds} pending refunds • Refunded: ${formatINR(Number(kpis.refunded_value))}`}
              icon={<AlertTriangle className="h-5 w-5" />}
              accent="gold"
              isDemo={false}
            />
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
            <div className="mm-card p-4">
              <p className="text-xs font-bold uppercase tracking-wider text-slate-500">Order Count</p>
              <p className="mt-1 text-xl font-extrabold text-forest-900">{kpis.total_orders}</p>
            </div>
            <div className="mm-card p-4">
              <p className="text-xs font-bold uppercase tracking-wider text-slate-500">Gross Order Value</p>
              <p className="mt-1 text-xl font-extrabold text-forest-900">
                {formatINR(Number(kpis.total_order_value))}
              </p>
            </div>
            <div className="mm-card p-4">
              <p className="text-xs font-bold uppercase tracking-wider text-slate-500">Captured Payment Value</p>
              <p className="mt-1 text-xl font-extrabold text-emerald-700">
                {formatINR(Number(kpis.captured_payment_value))}
              </p>
            </div>
            <div className="mm-card p-4">
              <p className="text-xs font-bold uppercase tracking-wider text-slate-500">Processed Refund Value</p>
              <p className="mt-1 text-xl font-extrabold text-amber-700">
                {formatINR(Number(kpis.refunded_value))}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <div className="mm-card min-w-0 p-5">
              <div className="mb-3">
                <h2 className="text-base font-bold text-forest-900">Orders Over Time (Last 30 Days)</h2>
                <p className="text-xs text-slate-500">Daily recorded order counts</p>
              </div>
              {analytics && analytics.orders_over_time.length > 0 ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={analytics.orders_over_time}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E7D5" />
                      <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#475569' }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#475569' }} />
                      <Tooltip />
                      <Bar dataKey="count" name="Orders" fill="#174D35" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="py-12 text-center text-xs text-slate-500">{t.admin.empty}</p>
              )}
            </div>

            <div className="mm-card min-w-0 p-5">
              <div className="mb-3">
                <h2 className="text-base font-bold text-forest-900">Crop Category Distribution</h2>
                <p className="text-xs text-slate-500">Live crop listings by category</p>
              </div>
              {analytics && analytics.crop_category_distribution.length > 0 ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={analytics.crop_category_distribution.map((x) => ({
                        ...x,
                        label: formatStatusLabel(x.label),
                      }))}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E7D5" />
                      <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#475569' }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#475569' }} />
                      <Tooltip />
                      <Bar dataKey="count" name="Listings" fill="#40916C" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="py-12 text-center text-xs text-slate-500">{t.admin.empty}</p>
              )}
            </div>
          </div>

          <div className="mm-card p-5">
            <h2 className="mb-3 text-base font-bold text-forest-900">Operational Queues</h2>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Link
                to={ROUTES.ADMIN.FARMERS}
                className="flex items-center justify-between rounded-xl border border-forest-100 bg-offwhite p-3.5 text-sm font-semibold text-forest-900 hover:border-forest-300"
              >
                <span className="flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-forest" />
                  <span>Farmer Verifications</span>
                </span>
                <span className="rounded-full bg-gold-100 px-2.5 py-0.5 text-xs font-bold text-gold-700">
                  {kpis.pending_farmer_verification}
                </span>
              </Link>
              <Link
                to={ROUTES.ADMIN.CROPS}
                className="flex items-center justify-between rounded-xl border border-forest-100 bg-offwhite p-3.5 text-sm font-semibold text-forest-900 hover:border-forest-300"
              >
                <span className="flex items-center gap-2">
                  <Sprout className="h-4 w-4 text-forest" />
                  <span>Moderation Queue</span>
                </span>
                <span className="rounded-full bg-gold-100 px-2.5 py-0.5 text-xs font-bold text-gold-700">
                  {kpis.pending_moderation_cases}
                </span>
              </Link>
              <Link
                to={ROUTES.ADMIN.PAYMENTS}
                className="flex items-center justify-between rounded-xl border border-forest-100 bg-offwhite p-3.5 text-sm font-semibold text-forest-900 hover:border-forest-300"
              >
                <span className="flex items-center gap-2">
                  <CreditCard className="h-4 w-4 text-forest" />
                  <span>Reconciliation Cases</span>
                </span>
                <span className="rounded-full bg-red-50 px-2.5 py-0.5 text-xs font-bold text-red-700">
                  {kpis.reconciliation_required_payments}
                </span>
              </Link>
              <Link
                to={ROUTES.ADMIN.LOGISTICS}
                className="flex items-center justify-between rounded-xl border border-forest-100 bg-offwhite p-3.5 text-sm font-semibold text-forest-900 hover:border-forest-300"
              >
                <span className="flex items-center gap-2">
                  <Truck className="h-4 w-4 text-forest" />
                  <span>Logistics Dispatch</span>
                </span>
                <span className="rounded-full bg-forest-100 px-2.5 py-0.5 text-xs font-bold text-forest-800">
                  {kpis.deliveries_in_transit}
                </span>
              </Link>
            </div>
          </div>
        </div>
      )}
    </DashboardLayout>
  );
};
