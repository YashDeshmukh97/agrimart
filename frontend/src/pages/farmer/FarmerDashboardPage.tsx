import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertCircle,
  ArrowRight,
  BarChart3,
  Bot,
  Gavel,
  MapPin,
  PackageCheck,
  PlusCircle,
  RefreshCw,
  Scale,
  ShieldCheck,
  Sprout,
  User,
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
import { BidSummary, getFarmerIncomingBids } from '../../api/bids';
import { ApiError } from '../../api/client';
import {
  CropListing,
  FarmerDashboardSummary,
  getFarmerDashboardSummary,
  getMyCrops,
} from '../../api/crops';
import { FarmerDemandSummaryResponse, getFarmerDemandSummary } from '../../api/demand';
import { getFarmerOrders, OrderSummary } from '../../api/orders';
import { getProfile, ProfileResponse } from '../../api/profile';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { DataTable, TableColumn } from '../../components/ui/DataTable';
import { EmptyState } from '../../components/ui/EmptyState';
import { PageHeader } from '../../components/ui/PageHeader';
import { DashboardSkeleton } from '../../components/ui/Skeleton';
import { StatCard } from '../../components/ui/StatCard';
import { useLanguage } from '../../context/LanguageContext';
import {
  getFarmerBidDetailPath,
  getFarmerOrderDetailPath,
  ROUTES,
} from '../../routes/routeConfig';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

interface FarmTimelineItem {
  id: string;
  kind: 'crop' | 'bid' | 'order';
  title: string;
  subtitle: string;
  status: string;
  timestamp: string;
  to: string;
}

export const FarmerDashboardPage: React.FC = () => {
  const { t, language } = useLanguage();
  const [summary, setSummary] = useState<FarmerDashboardSummary | null>(null);
  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [incomingBids, setIncomingBids] = useState<BidSummary[]>([]);
  const [recentOrders, setRecentOrders] = useState<OrderSummary[]>([]);
  const [myCrops, setMyCrops] = useState<CropListing[]>([]);
  const [demandSummary, setDemandSummary] = useState<FarmerDemandSummaryResponse | null>(null);
  const [chartMetric, setChartMetric] = useState<'value' | 'quantity'>('value');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [summaryRes, profileRes, bidsRes, ordersRes, cropsRes, demandRes] = await Promise.all([
        getFarmerDashboardSummary(),
        getProfile(),
        getFarmerIncomingBids({ page_size: 5 }),
        getFarmerOrders({ page_size: 5 }).catch(() => ({ items: [] as OrderSummary[] })),
        getMyCrops({ page_size: 30 }).catch(() => ({ items: [] as CropListing[] })),
        getFarmerDemandSummary(30).catch(() => null),
      ]);
      setSummary(summaryRes);
      setProfile(profileRes);
      setIncomingBids(bidsRes.items);
      setRecentOrders(ordersRes.items);
      setMyCrops(cropsRes.items);
      setDemandSummary(demandRes);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.farmerDash.loadError);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const greetingText = useMemo(() => {
    const hour = new Date().getHours();
    if (hour < 12) return t.phaseC.morningGreeting;
    if (hour < 17) return t.phaseC.afternoonGreeting;
    return t.phaseC.eveningGreeting;
  }, [t.phaseC.afternoonGreeting, t.phaseC.eveningGreeting, t.phaseC.morningGreeting]);

  // Compute available stock totals directly from live listings grouped cleanly by unit
  const availableStockInfo = useMemo(() => {
    const activeListings = myCrops.filter((c) => c.status === 'active');
    const byUnit = new Map<string, number>();
    for (const item of activeListings) {
      const qty = Number(item.quantity);
      if (Number.isFinite(qty) && qty > 0) {
        byUnit.set(item.unit, (byUnit.get(item.unit) ?? 0) + qty);
      }
    }
    if (byUnit.size === 0) {
      return { primaryNumeric: 0, displayText: '0', helper: t.phaseC.farmPulseSubtitle };
    }
    const entries = Array.from(byUnit.entries());
    const [firstUnit, firstQty] = entries[0];
    if (entries.length === 1) {
      return {
        primaryNumeric: firstQty,
        displayText: `${firstQty.toLocaleString('en-IN', { maximumFractionDigits: 2 })} ${firstUnit}`,
        helper: `${activeListings.length} active lots`,
      };
    }
    const breakdown = entries
      .map(([unit, qty]) => `${qty.toLocaleString('en-IN', { maximumFractionDigits: 1 })} ${unit}`)
      .join(' • ');
    return {
      primaryNumeric: null,
      displayText: `${firstQty.toLocaleString('en-IN', { maximumFractionDigits: 1 })} ${firstUnit} +`,
      helper: breakdown,
    };
  }, [myCrops, t.phaseC.farmPulseSubtitle]);

  // Build real chronological activity timeline from crops, incoming bids, and orders
  const activityTimeline = useMemo<FarmTimelineItem[]>(() => {
    const items: FarmTimelineItem[] = [];
    for (const crop of myCrops.slice(0, 5)) {
      items.push({
        id: `crop-${crop.id}`,
        kind: 'crop',
        title: crop.crop_name,
        subtitle: `${Number(crop.quantity)} ${crop.unit} • ${formatINR(Number(crop.min_price_per_unit), language)}/${crop.unit}`,
        status: crop.status,
        timestamp: crop.updated_at || crop.created_at,
        to: ROUTES.FARMER.CROPS,
      });
    }
    for (const bid of incomingBids) {
      items.push({
        id: `bid-${bid.id}`,
        kind: 'bid',
        title: `${bid.buyer.display_name} • ${bid.crop.crop_name}`,
        subtitle: `${formatINR(Number(bid.offered_price_per_unit), language)}/${bid.crop.unit} × ${Number(bid.quantity_requested)} ${bid.crop.unit}`,
        status: bid.status,
        timestamp: bid.updated_at || bid.created_at,
        to: getFarmerBidDetailPath(bid.id),
      });
    }
    for (const order of recentOrders) {
      items.push({
        id: `order-${order.id}`,
        kind: 'order',
        title: `${order.order_number} • ${order.crop_name}`,
        subtitle: `${order.buyer.display_name} • ${formatINR(Number(order.total_amount), language)}`,
        status: order.status,
        timestamp: order.updated_at || order.created_at,
        to: getFarmerOrderDetailPath(order.id),
      });
    }
    items.sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime());
    return items.slice(0, 6);
  }, [myCrops, incomingBids, recentOrders]);

  const recentColumns: TableColumn<CropListing>[] = [
    {
      key: 'crop',
      header: t.crops.colCrop,
      render: (row) => (
        <div>
          <p className="font-bold text-forest-900">{row.crop_name}</p>
          <p className="text-xs text-slate-500">
            {row.variety || row.category} • {row.quality_grade.toUpperCase()}
          </p>
        </div>
      ),
    },
    {
      key: 'qty',
      header: t.crops.quantityLabel,
      render: (row) => `${Number(row.quantity)} ${row.unit}`,
    },
    {
      key: 'price',
      header: t.crops.colAskingRate,
      align: 'right',
      render: (row) => (
        <span className="font-bold text-forest">
          {formatINR(Number(row.min_price_per_unit), language)}/{row.unit}
        </span>
      ),
    },
    {
      key: 'status',
      header: t.crops.colStatus,
      render: (row) => (
        <span
          className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(row.status)}`}
        >
          {formatStatusLabel(row.status, language)}
        </span>
      ),
    },
    {
      key: 'harvest',
      header: t.crops.harvestDateLabel,
      render: (row) => row.harvest_date,
    },
  ];

  const chartData =
    summary?.category_breakdown.map((item) => ({
      category: item.category,
      estimatedValue: Number(item.estimated_value),
      totalQuantity: Number(item.total_quantity),
      listingCount: item.listing_count,
    })) ?? [];

  const totalListingsSafe = Math.max(1, summary?.total_listings ?? 0);
  const activeSharePct = summary
    ? Math.round((summary.active_listings / totalListingsSafe) * 100)
    : 0;
  const draftSharePct = summary
    ? Math.round((summary.draft_listings / totalListingsSafe) * 100)
    : 0;
  const archivedSharePct = summary ? Math.max(0, 100 - activeSharePct - draftSharePct) : 0;

  return (
    <DashboardLayout role="farmer">
      <PageHeader
        title={t.farmerDash.title}
        subtitle={t.farmerDash.subtitle}
        actions={
          <>
            <Link to={ROUTES.FARMER.ADD_CROP} className="mm-btn-primary">
              <PlusCircle className="h-4 w-4" />
              <span>{t.crops.addPageTitle}</span>
            </Link>
            <Link to={ROUTES.FARMER.CROPS} className="mm-btn-secondary">
              <Sprout className="h-4 w-4" />
              <span>{t.farmerDash.manageCropsBtn}</span>
            </Link>
            <Link to={ROUTES.FARMER.BIDS} className="mm-btn-gold">
              <Gavel className="h-4 w-4" />
              <span>{t.farmerDash.incomingBidsBtn}</span>
            </Link>
          </>
        }
      />

      {loading ? (
        <DashboardSkeleton />
      ) : error || !summary || !profile ? (
        <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
          <AlertCircle className="h-8 w-8 text-red-600" />
          <p className="mt-3 text-sm font-bold text-slate-900">
            {error ?? t.farmerDash.unavailable}
          </p>
          <button type="button" onClick={() => void loadDashboard()} className="mm-btn-primary mt-4">
            <RefreshCw className="h-4 w-4" />
            <span>Retry</span>
          </button>
        </div>
      ) : (
        <div className="space-y-6">
          {/* Farm Pulse Contextual Greeting Banner */}
          <section
            aria-label={t.phaseC.farmPulseTitle}
            className="mm-card mm-animate-fade-up overflow-hidden border-forest-200 bg-gradient-to-r from-forest-900 via-forest-800 to-forest-700 p-6 text-white"
          >
            <div className="flex flex-col justify-between gap-5 lg:flex-row lg:items-center">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-gold/20 px-3 py-1 text-xs font-bold text-gold-200">
                    <Activity className="h-3.5 w-3.5" />
                    <span>{t.phaseC.farmPulseTitle}</span>
                  </span>
                  <span className="inline-flex items-center gap-1 rounded-full bg-white/10 px-2.5 py-1 text-xs font-semibold text-forest-100">
                    <MapPin className="h-3.5 w-3.5 text-gold-300" />
                    {[profile.district, profile.state].filter(Boolean).join(', ')}
                  </span>
                </div>
                <h2 className="mt-3 text-xl font-extrabold tracking-tight sm:text-2xl">
                  {greetingText}, {profile.full_name}
                </h2>
                <p className="mt-1 text-sm text-forest-100">{t.phaseC.farmPulseSubtitle}</p>
              </div>

              <div className="flex flex-wrap gap-2.5">
                {summary.incoming_open_bids > 0 && (
                  <Link to={ROUTES.FARMER.BIDS} className="mm-btn-gold text-xs">
                    <Gavel className="h-4 w-4" />
                    <span>
                      {t.phaseC.pendingBidsMetric} ({summary.incoming_open_bids})
                    </span>
                  </Link>
                )}
                {summary.active_orders_count > 0 && (
                  <Link
                    to={ROUTES.FARMER.ORDERS}
                    className="inline-flex min-h-[44px] items-center gap-2 rounded-xl border border-white/25 bg-white/10 px-4 py-2 text-xs font-bold text-white transition hover:bg-white/20"
                  >
                    <PackageCheck className="h-4 w-4" />
                    <span>
                      {t.phaseC.activeOrdersMetric} ({summary.active_orders_count})
                    </span>
                  </Link>
                )}
                <Link
                  to={ROUTES.FARMER.ASSISTANT}
                  className="inline-flex min-h-[44px] items-center gap-2 rounded-xl border border-gold/40 bg-gold/15 px-4 py-2 text-xs font-bold text-gold-200 transition hover:bg-gold/25"
                >
                  <Bot className="h-4 w-4" />
                  <span>{t.nav.kisanSahayak}</span>
                </Link>
                <Link
                  to={ROUTES.FARMER.DEMAND}
                  className="inline-flex min-h-[44px] items-center gap-2 rounded-xl border border-white/25 bg-white/10 px-4 py-2 text-xs font-bold text-white transition hover:bg-white/20"
                >
                  <BarChart3 className="h-4 w-4 text-gold-300" />
                  <span>{t.nav.buyerDemand}</span>
                </Link>
              </div>
            </div>

            {/* Listing Status Distribution Strip */}
            {summary.total_listings > 0 && (
              <div className="mt-5 border-t border-white/15 pt-4">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-forest-100">
                  <span className="font-bold text-white">{t.phaseC.statusDistributionTitle}</span>
                  <span>
                    {summary.active_listings} Active • {summary.draft_listings} Draft •{' '}
                    {summary.archived_or_sold_listings} Archived/Sold
                  </span>
                </div>
                <div className="mt-2 flex h-2.5 w-full overflow-hidden rounded-full bg-white/15">
                  {activeSharePct > 0 && (
                    <div
                      className="h-full bg-leaf-400 transition-all duration-500"
                      style={{ width: `${activeSharePct}%` }}
                      title={`Active: ${summary.active_listings}`}
                    />
                  )}
                  {draftSharePct > 0 && (
                    <div
                      className="h-full bg-gold-300 transition-all duration-500"
                      style={{ width: `${draftSharePct}%` }}
                      title={`Draft: ${summary.draft_listings}`}
                    />
                  )}
                  {archivedSharePct > 0 && (
                    <div
                      className="h-full bg-white/40 transition-all duration-500"
                      style={{ width: `${archivedSharePct}%` }}
                      title={`Archived/Sold: ${summary.archived_or_sold_listings}`}
                    />
                  )}
                </div>
              </div>
            )}
          </section>

          {/* 4 Animated Farm Pulse KPI Cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label={t.phaseC.activeCropsMetric}
              value={summary.active_listings}
              helperText={`${summary.total_listings} total • ${formatINR(Number(summary.estimated_active_value), language)} est.`}
              icon={<Sprout className="h-5 w-5" />}
              accent="forest"
              isDemo={false}
            />
            <StatCard
              label={t.phaseC.availableStockMetric}
              value={availableStockInfo.displayText}
              animatedNumber={availableStockInfo.primaryNumeric ?? undefined}
              formatValue={
                availableStockInfo.primaryNumeric !== null
                  ? (v) =>
                      `${v.toLocaleString('en-IN', { maximumFractionDigits: 1 })} ${
                        availableStockInfo.displayText.split(' ').slice(1).join(' ')
                      }`.trim()
                  : undefined
              }
              helperText={availableStockInfo.helper}
              icon={<Scale className="h-5 w-5" />}
              accent="leaf"
              isDemo={false}
            />
            <StatCard
              label={t.phaseC.pendingBidsMetric}
              value={summary.incoming_open_bids}
              helperText={`${summary.active_pool_memberships} group pool links`}
              icon={<Gavel className="h-5 w-5" />}
              accent="gold"
              isDemo={false}
            />
            <StatCard
              label={t.phaseC.activeOrdersMetric}
              value={summary.active_orders_count}
              helperText={`Completed: ${formatINR(Number(summary.completed_orders_value), language)}`}
              icon={<PackageCheck className="h-5 w-5" />}
              accent="forest"
              isDemo={false}
            />
          </div>

          {/* Chart & Farm Profile Row */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Real Category Breakdown Chart with Metric Toggle */}
            <div className="mm-card min-w-0 p-5 lg:col-span-7">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-bold text-forest-900">
                    {t.farmerDash.inventoryChartTitle}
                  </h2>
                  <p className="text-xs text-slate-500">
                    {t.farmerDash.inventoryChartSubtitle}
                  </p>
                </div>
                <div className="inline-flex rounded-xl border border-forest-100 bg-offwhite p-1 text-xs font-bold">
                  <button
                    type="button"
                    onClick={() => setChartMetric('value')}
                    className={`rounded-lg px-2.5 py-1 transition ${
                      chartMetric === 'value'
                        ? 'bg-forest text-white shadow-sm'
                        : 'text-slate-600 hover:text-forest'
                    }`}
                  >
                    {t.farmerDash.metricEstValue}
                  </button>
                  <button
                    type="button"
                    onClick={() => setChartMetric('quantity')}
                    className={`rounded-lg px-2.5 py-1 transition ${
                      chartMetric === 'quantity'
                        ? 'bg-forest text-white shadow-sm'
                        : 'text-slate-600 hover:text-forest'
                    }`}
                  >
                    {t.farmerDash.metricQuantity}
                  </button>
                </div>
              </div>

              {chartData.length === 0 ? (
                <EmptyState
                  title={t.farmerDash.emptyChartTitle}
                  description={t.farmerDash.emptyChartDesc}
                  action={
                    <Link to={ROUTES.FARMER.ADD_CROP} className="mm-btn-primary">
                      <PlusCircle className="h-4 w-4" />
                      <span>{t.farmerDash.addFirstCropBtn}</span>
                    </Link>
                  }
                />
              ) : (
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E7D5" />
                      <XAxis dataKey="category" tick={{ fontSize: 12, fill: '#475569' }} />
                      <YAxis tick={{ fontSize: 12, fill: '#475569' }} />
                      <Tooltip
                        formatter={(val: number) =>
                          chartMetric === 'value'
                            ? [formatINR(val, language), 'Estimated Value']
                            : [val.toLocaleString('en-IN'), 'Total Quantity']
                        }
                        contentStyle={{
                          borderRadius: '12px',
                          borderColor: '#D2E7DC',
                          fontSize: '12px',
                        }}
                      />
                      <Bar
                        dataKey={chartMetric === 'value' ? 'estimatedValue' : 'totalQuantity'}
                        name={chartMetric === 'value' ? 'Estimated Value (INR)' : 'Total Quantity'}
                        fill={chartMetric === 'value' ? '#174D35' : '#4F9D69'}
                        radius={[8, 8, 0, 0]}
                        animationDuration={500}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            {/* Real Farm Profile Card */}
            <div className="mm-card flex flex-col justify-between p-5 lg:col-span-5">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <User className="h-5 w-5 text-forest" />
                    <h2 className="text-base font-bold text-forest-900">{t.farmerDash.profileSummaryTitle}</h2>
                  </div>
                  <span
                    className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(profile.verification_status)}`}
                  >
                    <ShieldCheck className="h-3.5 w-3.5" />
                    <span>{formatStatusLabel(profile.verification_status, language)}</span>
                  </span>
                </div>

                <div className="mt-4 space-y-3 rounded-2xl border border-forest-100 bg-offwhite p-4 text-sm">
                  <div>
                    <p className="text-xs font-semibold text-slate-500">{t.farmerDash.farmerLabel}</p>
                    <p className="font-extrabold text-forest-900">{profile.full_name}</p>
                    <p className="mt-0.5 flex items-center gap-1 text-xs text-slate-600">
                      <MapPin className="h-3.5 w-3.5 text-leaf-600" />
                      {[profile.village_or_city, profile.district, profile.state]
                        .filter(Boolean)
                        .join(', ')}
                    </p>
                  </div>

                  <div className="grid grid-cols-2 gap-3 border-t border-forest-100 pt-3 text-xs">
                    <div>
                      <p className="text-slate-500">{t.farmerDash.farmSizeLabel}</p>
                      <p className="font-bold text-forest-900">
                        {profile.farmer_profile?.farm_size_acres
                          ? `${profile.farmer_profile.farm_size_acres} ${t.farmerDash.acresUnit}`
                          : t.farmerDash.notSpecified}
                      </p>
                    </div>
                    <div>
                      <p className="text-slate-500">{t.farmerDash.fpoLabel}</p>
                      <p className="font-bold text-forest-900">
                        {profile.farmer_profile?.fpo_name || t.farmerDash.independentLabel}
                      </p>
                    </div>
                  </div>

                  <div className="border-t border-forest-100 pt-3">
                    <p className="text-xs text-slate-500">{t.farmerDash.primaryCropsLabel}</p>
                    {profile.farmer_profile?.primary_crops.length ? (
                      <div className="mt-1.5 flex flex-wrap gap-1.5">
                        {profile.farmer_profile.primary_crops.map((crop) => (
                          <span
                            key={crop}
                            className="rounded-lg bg-leaf-100 px-2.5 py-0.5 text-xs font-bold text-forest-800"
                          >
                            {crop}
                          </span>
                        ))}
                      </div>
                    ) : (
                      <p className="mt-1 text-xs text-slate-500">{t.farmerDash.noPrimaryCrops}</p>
                    )}
                  </div>
                </div>
              </div>

              <div className="mt-5 grid grid-cols-2 gap-2.5">
                <Link to={ROUTES.FARMER.PROFILE} className="mm-btn-secondary w-full text-xs">
                  {t.farmerDash.editProfileBtn}
                </Link>
                <Link to={ROUTES.FARMER.ASSISTANT} className="mm-btn-gold w-full text-xs">
                  <Bot className="h-4 w-4" />
                  <span>Kisan Sahayak</span>
                </Link>
              </div>
            </div>
          </div>

          {/* Phase D2 Concise Buyer Demand Summary Card */}
          <section className="mm-card p-5" aria-labelledby="dashboard-demand-heading">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2
                  id="dashboard-demand-heading"
                  className="flex items-center gap-2 text-base font-bold text-forest-900"
                >
                  <BarChart3 className="h-4 w-4 text-forest" />
                  <span>{t.demand.dashboardCardTitle}</span>
                </h2>
                <p className="text-xs text-slate-500">{t.demand.dashboardCardSubtitle}</p>
              </div>
              <Link to={ROUTES.FARMER.DEMAND} className="mm-btn-secondary text-xs">
                <span>{t.demand.dashboardExploreBtn}</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>

            {!demandSummary || !demandSummary.has_sufficient_data ? (
              <div className="rounded-xl border border-forest-100 bg-offwhite px-4 py-4 text-xs text-slate-600">
                {t.demand.dashboardEmptyNote}{' '}
                {demandSummary && demandSummary.overview.registered_buyers_count > 0 && (
                  <span className="font-semibold text-forest-800">
                    ({demandSummary.overview.registered_buyers_count} {t.demand.registeredBuyersKpi})
                  </span>
                )}
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                <div className="rounded-xl border border-forest-100 bg-offwhite/80 p-3.5 text-xs">
                  <p className="font-semibold text-slate-500">{t.demand.qualifyingBuyersKpi}</p>
                  <p className="mt-1 text-xl font-extrabold text-forest-900">
                    {demandSummary.overview.qualifying_active_buyers}
                  </p>
                  <p className="mt-0.5 text-[11px] text-slate-500">
                    {demandSummary.overview.open_bid_count} {t.demand.signalOpenBid} •{' '}
                    {demandSummary.overview.confirmed_order_count} {t.demand.signalConfirmedOrder}
                  </p>
                </div>

                {demandSummary.farmer_matches.slice(0, 2).map((match) => (
                  <div
                    key={`${match.crop_name}-${match.unit}`}
                    className="rounded-xl border border-forest-100 bg-offwhite/80 p-3.5 text-xs"
                  >
                    <p className="font-bold text-forest-900">
                      {match.crop_name} ({match.category})
                    </p>
                    <p className="mt-1 text-amber-800">
                      {match.open_bid_count} {t.demand.signalOpenBid} (
                      {Number(match.open_bid_quantity).toLocaleString('en-IN')} {match.unit})
                    </p>
                    <p className="text-forest-800">
                      {match.confirmed_order_count} {t.demand.signalConfirmedOrder} (
                      {Number(match.confirmed_order_quantity).toLocaleString('en-IN')} {match.unit})
                    </p>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Real Activity Timeline + Incoming Bids / Listings */}
          <div className="mm-card p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-bold text-forest-900">
                  {t.phaseC.activityTimelineTitle}
                </h2>
                <p className="text-xs text-slate-500">{t.phaseC.activityTimelineDesc}</p>
              </div>
              <Link to={ROUTES.FARMER.ORDERS} className="text-xs font-bold text-forest hover:underline">
                {t.nav.orders} →
              </Link>
            </div>

            {activityTimeline.length === 0 ? (
              <p className="rounded-xl bg-offwhite px-4 py-6 text-center text-xs text-slate-500">
                {t.phaseC.emptyTimeline}
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {activityTimeline.map((item) => (
                  <Link
                    key={item.id}
                    to={item.to}
                    className="group flex items-center justify-between gap-3 rounded-xl border border-forest-100 bg-offwhite/70 p-3.5 text-xs transition hover:border-forest-300 hover:bg-forest-50/60"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase ${getStatusBadgeStyle(item.status)}`}
                        >
                          {formatStatusLabel(item.status, language)}
                        </span>
                        <span className="text-[11px] text-slate-400">
                          {new Date(item.timestamp).toLocaleDateString('en-IN')}
                        </span>
                      </div>
                      <p className="mt-1 truncate text-sm font-bold text-forest-900">
                        {item.title}
                      </p>
                      <p className="truncate text-slate-600">{item.subtitle}</p>
                    </div>
                    <ArrowRight className="h-4 w-4 shrink-0 text-slate-400 transition group-hover:translate-x-0.5 group-hover:text-forest" />
                  </Link>
                ))}
              </div>
            )}
          </div>

          <DataTable
            title={t.farmerDash.recentListingsTitle}
            columns={recentColumns}
            data={summary.recent_listings}
            rowKey={(row) => row.id}
            emptyTitle={t.farmerDash.emptyListingsTitle}
            emptyDescription={t.farmerDash.emptyListingsDesc}
            mobileScrollHint={t.crops.swipeTableHint}
          />

          <div>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-bold text-forest-900">{t.farmerDash.incomingBidsTitle}</h2>
              <Link to={ROUTES.FARMER.BIDS} className="text-xs font-bold text-forest hover:underline">
                {t.farmerDash.viewAllIncomingBids} →
              </Link>
            </div>
            <DataTable
              title={t.farmerDash.latestOffersTitle}
              mobileScrollHint={t.crops.swipeTableHint}
              columns={[
                {
                  key: 'buyer',
                  header: t.farmerDash.colBuyer,
                  render: (row) => (
                    <div>
                      <p className="font-bold text-forest-900">{row.buyer.display_name}</p>
                      {row.buyer.business_name && (
                        <p className="text-xs text-slate-500">{row.buyer.business_name}</p>
                      )}
                    </div>
                  ),
                },
                {
                  key: 'crop',
                  header: t.farmerDash.colCrop,
                  render: (row) => row.crop.crop_name,
                },
                {
                  key: 'offer',
                  header: t.farmerDash.colOfferedPrice,
                  align: 'right',
                  render: (row) => (
                    <span className="font-bold text-forest">
                      {formatINR(Number(row.offered_price_per_unit), language)}/{row.crop.unit}
                    </span>
                  ),
                },
                {
                  key: 'qty',
                  header: t.farmerDash.colQuantity,
                  render: (row) => `${Number(row.quantity_requested)} ${row.crop.unit}`,
                },
                {
                  key: 'status',
                  header: t.crops.colStatus,
                  render: (row) => (
                    <span
                      className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(row.status)}`}
                    >
                      {formatStatusLabel(row.status, language)}
                    </span>
                  ),
                },
                {
                  key: 'action',
                  header: t.farmerDash.colNegotiation,
                  align: 'right',
                  render: (row) => (
                    <Link
                      to={getFarmerBidDetailPath(row.id)}
                      className="rounded-lg bg-forest px-3 py-1.5 text-xs font-bold text-white hover:bg-forest-800"
                    >
                      {t.farmerDash.reviewBtn}
                    </Link>
                  ),
                },
              ]}
              data={incomingBids}
              rowKey={(row) => row.id}
              emptyTitle={t.farmerDash.emptyBidsTitle}
              emptyDescription={t.farmerDash.emptyBidsDesc}
            />
          </div>
        </div>
      )}
    </DashboardLayout>
  );
};
