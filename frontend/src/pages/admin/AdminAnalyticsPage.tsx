import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AdminAnalyticsData, getAdminAnalytics } from '../../api/admin';
import { ApiError } from '../../api/client';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { PageHeader } from '../../components/ui/PageHeader';
import { useLanguage } from '../../context/LanguageContext';
import { formatINR, formatStatusLabel } from '../../utils/formatters';

export const AdminAnalyticsPage: React.FC = () => {
  const { t } = useLanguage();
  const [days, setDays] = useState(30);
  const [data, setData] = useState<AdminAnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await getAdminAnalytics(days));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load analytics.');
    } finally {
      setLoading(false);
    }
  }, [days]);

  useEffect(() => {
    void loadAnalytics();
  }, [loadAnalytics]);

  return (
    <DashboardLayout role="admin">
      <PageHeader
        title={t.admin.analyticsTitle}
        subtitle={t.admin.analyticsSubtitle}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Analytics range"
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              className="mm-input py-2 text-xs"
            >
              <option value={7}>Last 7 Days</option>
              <option value={30}>Last 30 Days</option>
              <option value={90}>Last 90 Days</option>
            </select>
            <button
              type="button"
              onClick={() => void loadAnalytics()}
              className="mm-btn-secondary"
              disabled={loading}
            >
              <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
              <span>{t.admin.refresh}</span>
            </button>
          </div>
        }
      />

      {loading ? (
        <div className="flex min-h-[260px] items-center justify-center">
          <LoadingSpinner size="lg" label={t.admin.loading} />
        </div>
      ) : error || !data ? (
        <div className="mm-card border-red-200 bg-red-50 p-6 text-sm text-red-700">
          {error ?? 'Failed to load analytics.'}
        </div>
      ) : (
        <div className="space-y-6">
          <div className="mm-card p-5 space-y-3">
            <h2 className="text-base font-bold text-forest-900">Financial & Volume Separation</h2>
            <p className="text-xs text-slate-600">{data.financial_summary.disclaimer}</p>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl bg-offwhite p-3.5">
                <p className="text-xs font-bold text-slate-500">Order Transaction Count</p>
                <p className="text-lg font-extrabold text-forest-900">
                  {data.financial_summary.transaction_count}
                </p>
              </div>
              <div className="rounded-xl bg-offwhite p-3.5">
                <p className="text-xs font-bold text-slate-500">Gross Order Value</p>
                <p className="text-lg font-extrabold text-forest-900">
                  {formatINR(Number(data.financial_summary.total_order_value))}
                </p>
              </div>
              <div className="rounded-xl bg-emerald-50 p-3.5">
                <p className="text-xs font-bold text-emerald-800">Captured Payments</p>
                <p className="text-lg font-extrabold text-emerald-900">
                  {formatINR(Number(data.financial_summary.captured_payment_value))}
                </p>
              </div>
              <div className="rounded-xl bg-amber-50 p-3.5">
                <p className="text-xs font-bold text-amber-800">Refunded Value</p>
                <p className="text-lg font-extrabold text-amber-900">
                  {formatINR(Number(data.financial_summary.refunded_value))}
                </p>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <div className="mm-card p-5">
              <h2 className="mb-3 text-sm font-bold text-forest-900">User Registration Trend</h2>
              {data.user_registration_trend.length > 0 ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={data.user_registration_trend}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E7D5" />
                      <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Area
                        type="monotone"
                        dataKey="count"
                        name="Registrations"
                        stroke="#174D35"
                        fill="#D8F3DC"
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="py-12 text-center text-xs text-slate-500">{t.admin.empty}</p>
              )}
            </div>

            <div className="mm-card p-5">
              <h2 className="mb-3 text-sm font-bold text-forest-900">Farmer vs Buyer Growth</h2>
              {data.farmer_buyer_growth.length > 0 ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={data.farmer_buyer_growth}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E7D5" />
                      <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Line type="monotone" dataKey="farmers" name="Farmers" stroke="#1B4332" strokeWidth={2} />
                      <Line type="monotone" dataKey="buyers" name="Buyers" stroke="#D97706" strokeWidth={2} />
                      <Line type="monotone" dataKey="transporters" name="Transporters" stroke="#2D6A4F" strokeWidth={2} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="py-12 text-center text-xs text-slate-500">{t.admin.empty}</p>
              )}
            </div>

            <div className="mm-card p-5">
              <h2 className="mb-3 text-sm font-bold text-forest-900">
                Order Completion vs Cancellation
              </h2>
              {data.order_completion_vs_cancellation.length > 0 ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.order_completion_vs_cancellation}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E7D5" />
                      <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="completed" name="Completed" fill="#2D6A4F" stackId="a" />
                      <Bar dataKey="active" name="Active" fill="#E9C46A" stackId="a" />
                      <Bar dataKey="cancelled" name="Cancelled" fill="#DC2626" stackId="a" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="py-12 text-center text-xs text-slate-500">{t.admin.empty}</p>
              )}
            </div>

            <div className="mm-card p-5">
              <h2 className="mb-3 text-sm font-bold text-forest-900">Bid Acceptance Trend</h2>
              {data.bid_acceptance_trend.length > 0 ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.bid_acceptance_trend}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E7D5" />
                      <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="count" name="Accepted Bids" fill="#1B4332" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="py-12 text-center text-xs text-slate-500">{t.admin.empty}</p>
              )}
            </div>

            <div className="mm-card p-5">
              <h2 className="mb-3 text-sm font-bold text-forest-900">Crop Listing Status Distribution</h2>
              {data.crop_status_distribution.length > 0 ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={data.crop_status_distribution.map((x) => ({
                        ...x,
                        label: formatStatusLabel(x.label),
                      }))}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E7D5" />
                      <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="count" name="Listings" fill="#40916C" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="py-12 text-center text-xs text-slate-500">{t.admin.empty}</p>
              )}
            </div>

            <div className="mm-card p-5 space-y-5">
              <div>
                <h2 className="mb-2 text-sm font-bold text-forest-900">
                  Delivery Status Distribution
                </h2>
                {data.delivery_status_distribution.length > 0 ? (
                  <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">
                    {data.delivery_status_distribution.map((d) => (
                      <div key={d.label} className="rounded-lg bg-offwhite px-3 py-2">
                        <p className="font-semibold text-slate-600">{formatStatusLabel(d.label)}</p>
                        <p className="text-base font-extrabold text-forest-900">{d.count}</p>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-slate-500">{t.admin.empty}</p>
                )}
              </div>

              <div className="border-t border-slate-100 pt-4">
                <h2 className="mb-2 text-sm font-bold text-forest-900">
                  Payment Status Distribution
                </h2>
                {data.payment_status_distribution.length > 0 ? (
                  <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">
                    {data.payment_status_distribution.map((p) => (
                      <div key={p.label} className="rounded-lg bg-offwhite px-3 py-2">
                        <p className="font-semibold text-slate-600">{formatStatusLabel(p.label)}</p>
                        <p className="text-base font-extrabold text-forest-900">{p.count}</p>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-slate-500">{t.admin.empty}</p>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </DashboardLayout>
  );
};
