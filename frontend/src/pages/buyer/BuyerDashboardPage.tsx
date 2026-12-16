import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  ArrowRight,
  Building2,
  Calendar,
  CheckCircle2,
  Gavel,
  Layers,
  MapPin,
  PackageCheck,
  RefreshCw,
  Scale,
  Sprout,
  Store,
  UserCog,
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
import { BidSummary, getMyBuyerBids } from '../../api/bids';
import { ApiError } from '../../api/client';
import {
  BuyerDashboardSummary,
  getBuyerDashboardSummary,
} from '../../api/marketplace';
import { getMyBuyerOrders, OrderSummary } from '../../api/orders';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { HarvestJourney } from '../../components/orders/HarvestJourney';
import { CropImage } from '../../components/ui/CropImage';
import { DemoDataBadge } from '../../components/ui/DemoDataBadge';
import { EmptyState } from '../../components/ui/EmptyState';
import { PageHeader } from '../../components/ui/PageHeader';
import { DashboardSkeleton } from '../../components/ui/Skeleton';
import { StatCard } from '../../components/ui/StatCard';
import { useLanguage } from '../../context/LanguageContext';
import {
  getBuyerBidDetailPath,
  getBuyerOrderDetailPath,
  getMarketplaceDetailPath,
  ROUTES,
} from '../../routes/routeConfig';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

export const BuyerDashboardPage: React.FC = () => {
  const { t } = useLanguage();
  const [summary, setSummary] = useState<BuyerDashboardSummary | null>(null);
  const [myBids, setMyBids] = useState<BidSummary[]>([]);
  const [myOrders, setMyOrders] = useState<OrderSummary[]>([]);
  const [chartMetric, setChartMetric] = useState<'listings' | 'quantity'>('listings');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [summaryRes, bidsRes, ordersRes] = await Promise.all([
        getBuyerDashboardSummary(),
        getMyBuyerBids({ page_size: 5 }).catch(() => ({ items: [] as BidSummary[] })),
        getMyBuyerOrders({ page_size: 5 }).catch(() => ({ items: [] as OrderSummary[] })),
      ]);
      setSummary(summaryRes);
      setMyBids(bidsRes.items);
      setMyOrders(ordersRes.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.buyerDashboard.loadError);
    } finally {
      setLoading(false);
    }
  }, [t.buyerDashboard.loadError]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const greetingText = useMemo(() => {
    const hour = new Date().getHours();
    if (hour < 12) return t.phaseC.morningGreeting;
    if (hour < 17) return t.phaseC.afternoonGreeting;
    return t.phaseC.eveningGreeting;
  }, [t.phaseC.afternoonGreeting, t.phaseC.eveningGreeting, t.phaseC.morningGreeting]);

  const chartData =
    summary?.category_breakdown.map((cat) => ({
      category: cat.category,
      listingCount: cat.listing_count,
      totalQuantity: Number(cat.total_quantity),
    })) ?? [];

  const activeBidsCount = myBids.filter(
    (b) => b.status === 'pending' || b.status === 'countered' || b.status === 'accepted'
  ).length;
  const liveOrdersCount = myOrders.filter(
    (o) => o.status !== 'completed' && o.status !== 'cancelled'
  ).length;

  return (
    <DashboardLayout role="buyer">
      <PageHeader
        title={t.buyerDashboard.title}
        subtitle={t.buyerDashboard.subtitle}
        actions={
          <>
            <Link to={ROUTES.BUYER.MARKETPLACE} className="mm-btn-primary">
              <Store className="h-4 w-4" />
              <span>{t.buyerDashboard.browseMarketplace}</span>
            </Link>
            <Link to={ROUTES.BUYER.BIDS} className="mm-btn-secondary">
              <Gavel className="h-4 w-4" />
              <span>{t.phaseC.myBidsAction}</span>
            </Link>
            <Link to={ROUTES.BUYER.ORDERS} className="mm-btn-gold">
              <PackageCheck className="h-4 w-4" />
              <span>{t.phaseC.myOrdersAction}</span>
            </Link>
          </>
        }
      />

      {loading ? (
        <DashboardSkeleton />
      ) : error || !summary ? (
        <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
          <AlertCircle className="h-8 w-8 text-red-600" />
          <p className="mt-3 text-sm font-bold text-slate-900">
            {error ?? t.buyerDashboard.loadError}
          </p>
          <button
            type="button"
            onClick={() => void loadDashboard()}
            className="mm-btn-primary mt-4"
          >
            <RefreshCw className="h-4 w-4" />
            <span>{t.common.retry}</span>
          </button>
        </div>
      ) : (
        <div className="space-y-6">
          {/* Personalized Welcome Banner with Time Greeting & Live Counters */}
          <div className="mm-card mm-animate-fade-up flex flex-col justify-between gap-4 border-forest-200 bg-gradient-to-r from-forest-900 via-forest-800 to-forest-700 p-6 text-white lg:flex-row lg:items-center">
            <div className="min-w-0">
              <p className="text-xs font-bold uppercase tracking-wider text-gold-300">
                {greetingText}, {summary.buyer_name}
              </p>
              <h2 className="mt-1 flex flex-wrap items-center gap-2 text-xl font-extrabold">
                <Building2 className="h-5 w-5 text-gold-300" />
                <span>{summary.business_name || t.buyerDashboard.completeProfileHint}</span>
                {summary.business_type && (
                  <span className="rounded-full bg-white/15 px-2.5 py-0.5 text-xs font-semibold capitalize text-offwhite">
                    {summary.business_type.replace('_', ' ')}
                  </span>
                )}
              </h2>
              <p className="mt-1.5 text-sm text-forest-100">{t.buyerDashboard.welcomeDesc}</p>
            </div>
            <div className="flex flex-wrap items-center gap-2.5 self-start lg:self-center">
              <Link
                to={ROUTES.BUYER.BIDS}
                className="inline-flex min-h-[44px] items-center gap-2 rounded-xl border border-white/25 bg-white/10 px-4 py-2 text-xs font-bold text-white transition hover:bg-white/20"
              >
                <Gavel className="h-4 w-4 text-gold-300" />
                <span>
                  {t.phaseC.activeBidsLabel}: {activeBidsCount}
                </span>
              </Link>
              <Link
                to={ROUTES.BUYER.ORDERS}
                className="inline-flex min-h-[44px] items-center gap-2 rounded-xl border border-white/25 bg-white/10 px-4 py-2 text-xs font-bold text-white transition hover:bg-white/20"
              >
                <PackageCheck className="h-4 w-4 text-gold-300" />
                <span>
                  {t.phaseC.activeOrdersLabel}: {liveOrdersCount}
                </span>
              </Link>
              <Link
                to={ROUTES.BUYER.MARKETPLACE}
                className="mm-btn-gold shrink-0"
              >
                <Store className="h-4 w-4" />
                <span>{t.buyerDashboard.browseMarketplace}</span>
              </Link>
            </div>
          </div>

          {/* 4 Animated Overview StatCards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label={t.buyerDashboard.availableListings}
              value={summary.available_crop_listings}
              helperText={t.buyerDashboard.activeListingsHelp}
              icon={<Sprout className="h-5 w-5" />}
              accent="forest"
              isDemo={false}
            />
            <StatCard
              label={t.buyerDashboard.availableCategories}
              value={summary.available_crop_categories}
              helperText={t.buyerDashboard.activeCategoriesHelp}
              icon={<Layers className="h-5 w-5" />}
              accent="leaf"
              isDemo={false}
            />
            <StatCard
              label={t.buyerDashboard.activeFarmers}
              value={summary.active_farmers}
              helperText={t.buyerDashboard.activeFarmersHelp}
              icon={<Users className="h-5 w-5" />}
              accent="gold"
              isDemo={false}
            />
            <StatCard
              label={t.buyerDashboard.availableQuantity}
              value={Number(summary.available_crop_quantity)}
              formatValue={(v) =>
                v.toLocaleString('en-IN', { maximumFractionDigits: 1 })
              }
              helperText={t.buyerDashboard.availableQuantityHelp}
              icon={<Scale className="h-5 w-5" />}
              accent="forest"
              isDemo={false}
            />
          </div>

          {/* Live Order Journey + Active Bids Overview */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="mm-card p-5 lg:col-span-6">
              <div className="mb-4 flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-bold text-forest-900">
                    {t.phaseC.orderProgressTitle}
                  </h2>
                  <p className="text-xs text-slate-500">{t.phaseC.buyerActivityDesc}</p>
                </div>
                <Link to={ROUTES.BUYER.ORDERS} className="text-xs font-bold text-forest hover:underline">
                  {t.phaseC.myOrdersAction} →
                </Link>
              </div>

              {myOrders.length === 0 ? (
                <p className="rounded-xl bg-offwhite px-4 py-6 text-center text-xs text-slate-600">
                  {t.phaseC.noActiveOrdersBuyer}
                </p>
              ) : (
                <div className="space-y-3">
                  {myOrders.slice(0, 3).map((order) => (
                    <Link
                      key={order.id}
                      to={getBuyerOrderDetailPath(order.id)}
                      className="block rounded-xl border border-forest-100 bg-offwhite/70 p-3.5 transition hover:border-forest-300 hover:bg-forest-50/60"
                    >
                      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                        <div className="min-w-0">
                          <p className="text-xs font-bold text-forest">{order.order_number}</p>
                          <p className="truncate text-sm font-extrabold text-forest-900">
                            {order.crop_name} • {Number(order.quantity)} {order.unit}
                          </p>
                        </div>
                        <span
                          className={`inline-flex rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(order.status)}`}
                        >
                          {formatStatusLabel(order.status)}
                        </span>
                      </div>
                      <HarvestJourney orderStatus={order.status} compact />
                    </Link>
                  ))}
                </div>
              )}
            </div>

            <div className="mm-card p-5 lg:col-span-6">
              <div className="mb-4 flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-bold text-forest-900">
                    {t.phaseC.activeBidsLabel}
                  </h2>
                  <p className="text-xs text-slate-500">{t.phaseC.buyerActivityTitle}</p>
                </div>
                <Link to={ROUTES.BUYER.BIDS} className="text-xs font-bold text-forest hover:underline">
                  {t.phaseC.myBidsAction} →
                </Link>
              </div>

              {myBids.length === 0 ? (
                <EmptyState
                  title={t.phaseC.activeBidsLabel}
                  description={t.buyerDashboard.emptyDesc}
                  action={
                    <Link to={ROUTES.BUYER.MARKETPLACE} className="mm-btn-primary text-xs">
                      <Store className="h-4 w-4" />
                      <span>{t.phaseC.browseAllCropsAction}</span>
                    </Link>
                  }
                />
              ) : (
                <div className="space-y-2.5">
                  {myBids.slice(0, 4).map((bid) => (
                    <Link
                      key={bid.id}
                      to={getBuyerBidDetailPath(bid.id)}
                      className="group flex items-center justify-between gap-3 rounded-xl border border-forest-100 bg-offwhite/70 p-3 text-xs transition hover:border-forest-300 hover:bg-forest-50/60"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-bold text-forest-900">
                          {bid.crop.crop_name}
                        </p>
                        <p className="truncate text-slate-600">
                          {formatINR(Number(bid.offered_price_per_unit))}/{bid.crop.unit} ×{' '}
                          {Number(bid.quantity_requested)} {bid.crop.unit} • {bid.farmer.display_name}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <span
                          className={`inline-flex rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(bid.status)}`}
                        >
                          {formatStatusLabel(bid.status)}
                        </span>
                        <ArrowRight className="h-4 w-4 text-slate-400 transition group-hover:translate-x-0.5 group-hover:text-forest" />
                      </div>
                    </Link>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Supply Breakdown Chart & Shortcuts */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="mm-card min-w-0 p-5 lg:col-span-7">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-bold text-forest-900">
                    {t.buyerDashboard.supplyByCategoryTitle}
                  </h2>
                  <p className="text-xs text-slate-500">{t.buyerDashboard.supplyByCategoryDesc}</p>
                </div>
                <div className="inline-flex rounded-xl border border-forest-100 bg-offwhite p-1 text-xs font-bold">
                  <button
                    type="button"
                    onClick={() => setChartMetric('listings')}
                    className={`rounded-lg px-2.5 py-1 transition ${
                      chartMetric === 'listings'
                        ? 'bg-forest text-white shadow-sm'
                        : 'text-slate-600 hover:text-forest'
                    }`}
                  >
                    Listings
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
                    Quantity
                  </button>
                </div>
              </div>

              {chartData.length === 0 ? (
                <EmptyState
                  title={t.buyerDashboard.emptyTitle}
                  description={t.buyerDashboard.emptyDesc}
                  action={
                    <Link to={ROUTES.BUYER.MARKETPLACE} className="mm-btn-primary">
                      <Store className="h-4 w-4" />
                      <span>{t.buyerDashboard.browseMarketplace}</span>
                    </Link>
                  }
                />
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E7D5" />
                      <XAxis dataKey="category" tick={{ fontSize: 12, fill: '#475569' }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: '#475569' }} />
                      <Tooltip
                        contentStyle={{
                          borderRadius: '12px',
                          borderColor: '#D2E7DC',
                          fontSize: '12px',
                        }}
                      />
                      <Bar
                        dataKey={chartMetric === 'listings' ? 'listingCount' : 'totalQuantity'}
                        name={
                          chartMetric === 'listings'
                            ? t.buyerDashboard.availableListings
                            : t.buyerDashboard.availableQuantity
                        }
                        fill={chartMetric === 'listings' ? '#174D35' : '#4F9D69'}
                        radius={[8, 8, 0, 0]}
                        animationDuration={500}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="mm-card flex flex-col justify-between p-5 lg:col-span-5">
              <div>
                <h2 className="text-base font-bold text-forest-900">
                  {t.buyerDashboard.shortcutsTitle}
                </h2>

                <div className="mt-4 space-y-2.5">
                  <Link
                    to={ROUTES.BUYER.MARKETPLACE}
                    className="flex items-center justify-between rounded-xl border border-forest-100 bg-offwhite px-4 py-3 text-sm font-bold text-forest-900 transition hover:border-forest-300 hover:bg-forest-50"
                  >
                    <span className="inline-flex items-center gap-2">
                      <Store className="h-4 w-4 text-forest" />
                      {t.buyerDashboard.browseAllCrops}
                    </span>
                    <span className="text-xs font-semibold text-leaf-700">→</span>
                  </Link>

                  <Link
                    to={ROUTES.BUYER.GROUP_POOLS}
                    className="flex items-center justify-between rounded-xl border border-forest-100 bg-offwhite px-4 py-3 text-sm font-bold text-forest-900 transition hover:border-forest-300 hover:bg-forest-50"
                  >
                    <span className="inline-flex items-center gap-2">
                      <Users className="h-4 w-4 text-forest" />
                      {t.pools.buyerTitle}
                    </span>
                    <span className="text-xs font-semibold text-leaf-700">→</span>
                  </Link>

                  <Link
                    to={ROUTES.BUYER.PROFILE}
                    className="flex items-center justify-between rounded-xl border border-forest-100 bg-offwhite px-4 py-3 text-sm font-bold text-forest-900 transition hover:border-forest-300 hover:bg-forest-50"
                  >
                    <span className="inline-flex items-center gap-2">
                      <UserCog className="h-4 w-4 text-forest" />
                      {t.buyerDashboard.updateBuyerProfile}
                    </span>
                    <span className="text-xs font-semibold text-leaf-700">→</span>
                  </Link>

                  <Link
                    to={ROUTES.BUYER.ORDERS}
                    className="flex items-center justify-between rounded-xl border border-forest-100 bg-offwhite px-4 py-3 text-sm font-bold text-forest-900 transition hover:border-forest-300 hover:bg-forest-50"
                  >
                    <span className="inline-flex items-center gap-2">
                      <PackageCheck className="h-4 w-4 text-forest" />
                      {t.orders.viewAllOrders}
                    </span>
                    <span className="text-xs font-semibold text-leaf-700">→</span>
                  </Link>
                </div>

                <div className="mt-5">
                  <p className="text-xs font-bold uppercase tracking-wide text-slate-500">
                    {t.buyerDashboard.exploreCategories}
                  </p>
                  {summary.category_breakdown.length === 0 ? (
                    <p className="mt-2 text-xs text-slate-500">{t.buyerDashboard.emptyTitle}</p>
                  ) : (
                    <div className="mt-2 flex flex-wrap gap-2">
                      {summary.category_breakdown.map((cat) => (
                        <Link
                          key={cat.category}
                          to={`${ROUTES.BUYER.MARKETPLACE}?category=${encodeURIComponent(cat.category)}`}
                          className="inline-flex items-center gap-1.5 rounded-xl border border-forest-200 bg-white px-3 py-1.5 text-xs font-bold text-forest transition hover:border-forest-400 hover:bg-forest-50"
                        >
                          <span>{cat.category}</span>
                          <span className="rounded-full bg-forest-50 px-1.5 py-0.5 text-[11px] text-forest-700">
                            {cat.listing_count}
                          </span>
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>

          {/* Recently Added Eligible Crops */}
          <div>
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-lg font-extrabold text-forest-900">
                  {t.buyerDashboard.recentCropsTitle}
                </h2>
                <p className="text-xs text-slate-500">{t.buyerDashboard.recentCropsDesc}</p>
              </div>
              <Link to={ROUTES.BUYER.MARKETPLACE} className="mm-btn-secondary text-xs">
                {t.buyerDashboard.browseAllCrops}
              </Link>
            </div>

            {summary.recent_crops.length === 0 ? (
              <EmptyState
                title={t.buyerDashboard.emptyTitle}
                description={t.buyerDashboard.emptyDesc}
                action={
                  <Link to={ROUTES.BUYER.MARKETPLACE} className="mm-btn-primary">
                    <Store className="h-4 w-4" />
                    <span>{t.buyerDashboard.browseMarketplace}</span>
                  </Link>
                }
              />
            ) : (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
                {summary.recent_crops.map((crop) => {
                  const qtyNum = Number(crop.quantity);
                  const stockTag =
                    qtyNum <= 0
                      ? t.phaseC.soldOutTag
                      : qtyNum <= 25
                        ? t.phaseC.lowStockTag
                        : t.phaseC.stockAvailableTag;

                  return (
                    <div
                      key={crop.id}
                      className="mm-card-interactive mm-animate-fade-up flex flex-col justify-between overflow-hidden"
                    >
                      <div>
                        <div className="relative">
                          <CropImage
                            src={crop.image_urls[0]}
                            alt={crop.crop_name}
                            category={crop.category}
                            className="h-40 w-full"
                          />
                          {crop.is_demo && (
                            <div className="absolute right-3 top-3">
                              <DemoDataBadge />
                            </div>
                          )}
                          <span className="absolute bottom-2.5 left-3 rounded-full bg-white/95 px-2.5 py-0.5 text-[11px] font-bold text-forest shadow-sm">
                            {stockTag}
                          </span>
                        </div>
                        <div className="p-4">
                          <div className="flex items-center justify-between gap-2">
                            <span className="rounded-lg bg-forest-50 px-2.5 py-0.5 text-xs font-bold text-forest">
                              {crop.category} • {crop.quality_grade.toUpperCase()}
                            </span>
                            <span className="text-sm font-extrabold text-forest">
                              {formatINR(Number(crop.min_price_per_unit))}/{crop.unit}
                            </span>
                          </div>
                          <h3 className="mt-2.5 text-base font-extrabold text-forest-900">
                            {crop.crop_name}
                            {crop.variety ? ` (${crop.variety})` : ''}
                          </h3>
                          <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-slate-600">
                            <span className="inline-flex items-center gap-1 font-semibold">
                              {crop.farmer.display_name}
                              {crop.farmer.verification_status === 'verified' && (
                                <CheckCircle2 className="h-3.5 w-3.5 text-leaf-600" />
                              )}
                            </span>
                            <span>•</span>
                            <span className="inline-flex items-center gap-1">
                              <MapPin className="h-3.5 w-3.5 text-leaf-600" />
                              {crop.district}, {crop.state}
                            </span>
                          </div>
                        </div>
                      </div>
                      <div className="flex items-center justify-between border-t border-slate-100 bg-offwhite/60 px-4 py-3 text-xs">
                        <div>
                          <p className="font-bold text-forest-900">
                            {qtyNum} {crop.unit}
                          </p>
                          <p className="inline-flex items-center gap-1 text-[11px] text-slate-500">
                            <Calendar className="h-3 w-3" />
                            {t.buyerDashboard.harvestLabel}: {crop.harvest_date}
                          </p>
                        </div>
                        <Link
                          to={getMarketplaceDetailPath('buyer', crop.id)}
                          className="mm-btn-primary px-3.5 py-2 text-xs"
                        >
                          {t.buyerDashboard.viewDetails}
                        </Link>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}
    </DashboardLayout>
  );
};
