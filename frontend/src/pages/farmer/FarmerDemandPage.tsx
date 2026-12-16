import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertCircle,
  ArrowRight,
  BarChart3,
  Clock,
  Filter,
  Gavel,
  MapPin,
  PackageCheck,
  PlusCircle,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Sprout,
  Store,
  TrendingUp,
  Users,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ApiError } from '../../api/client';
import {
  BuyerDemandInsightsResponse,
  CropDemandRow,
  DemandSortBy,
  getBuyerDemandInsights,
  UnitVolumeItem,
} from '../../api/demand';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { EmptyState } from '../../components/ui/EmptyState';
import { PageHeader } from '../../components/ui/PageHeader';
import { DashboardSkeleton } from '../../components/ui/Skeleton';
import { StatCard } from '../../components/ui/StatCard';
import { useLanguage } from '../../context/LanguageContext';
import { ROUTES } from '../../routes/routeConfig';
import { formatINR } from '../../utils/formatters';

function formatUnitVolumes(items: UnitVolumeItem[], fallbackLabel: string): string {
  if (!items || items.length === 0) return fallbackLabel;
  return items
    .map(
      (item) =>
        `${Number(item.quantity).toLocaleString('en-IN', { maximumFractionDigits: 2 })} ${item.unit}`
    )
    .join(' • ');
}

export const FarmerDemandPage: React.FC = () => {
  const { t } = useLanguage();
  const td = t.demand;

  const [data, setData] = useState<BuyerDemandInsightsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Form filter inputs & applied filters
  const [cropQuery, setCropQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('');
  const [selectedState, setSelectedState] = useState('');
  const [selectedDistrict, setSelectedDistrict] = useState('');
  const [periodDays, setPeriodDays] = useState<number>(30);
  const [sortBy, setSortBy] = useState<DemandSortBy>('demand_score');
  const [page, setPage] = useState(1);

  const [appliedCrop, setAppliedCrop] = useState('');
  const [appliedCategory, setAppliedCategory] = useState('');
  const [appliedState, setAppliedState] = useState('');
  const [appliedDistrict, setAppliedDistrict] = useState('');

  const loadInsights = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await getBuyerDemandInsights({
        crop_name: appliedCrop || undefined,
        category: appliedCategory || undefined,
        state: appliedState || undefined,
        district: appliedDistrict || undefined,
        period_days: periodDays,
        sort_by: sortBy,
        page,
        page_size: 10,
      });
      setData(response);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : td.errorTitle);
    } finally {
      setLoading(false);
    }
  }, [
    appliedCategory,
    appliedCrop,
    appliedDistrict,
    appliedState,
    page,
    periodDays,
    sortBy,
    td.errorTitle,
  ]);

  useEffect(() => {
    void loadInsights();
  }, [loadInsights]);

  const handleApplyFilters = (e: React.FormEvent) => {
    e.preventDefault();
    setAppliedCrop(cropQuery.trim());
    setAppliedCategory(selectedCategory);
    setAppliedState(selectedState);
    setAppliedDistrict(selectedDistrict);
    setPage(1);
  };

  const handleResetFilters = () => {
    setCropQuery('');
    setSelectedCategory('');
    setSelectedDistrict('');
    setSelectedState('');
    setAppliedCrop('');
    setAppliedCategory('');
    setAppliedState('');
    setAppliedDistrict('');
    setPeriodDays(30);
    setSortBy('demand_score');
    setPage(1);
  };

  const overview = data?.overview;

  const categoryChartData = useMemo(() => {
    if (!data?.popular_categories.length) return [];
    return data.popular_categories.map((cat) => ({
      category: cat.category,
      openBids: cat.open_bid_count,
      confirmedOrders: cat.confirmed_order_count,
      preferredBuyers: cat.preferred_buyer_profiles,
    }));
  }, [data?.popular_categories]);

  const matchBadgeLabel = (
    reason: 'active_listing_match' | 'profile_crop_match' | 'district_market_match'
  ) => {
    if (reason === 'active_listing_match') return td.matchActiveListing;
    if (reason === 'profile_crop_match') return td.matchProfileCrop;
    return td.matchDistrictMarket;
  };

  return (
    <DashboardLayout role="farmer">
      <PageHeader
        title={td.title}
        subtitle={td.subtitle}
        actions={
          <div className="flex flex-wrap gap-2">
            <Link to={ROUTES.FARMER.ADD_CROP} className="mm-btn-primary text-xs">
              <PlusCircle className="h-4 w-4" />
              <span>{td.addMatchingCropCta}</span>
            </Link>
            <Link to={ROUTES.FARMER.MARKETPLACE} className="mm-btn-secondary text-xs">
              <Store className="h-4 w-4" />
              <span>{td.openMarketplaceCta}</span>
            </Link>
          </div>
        }
      />

      {/* Non-PII & Calculation Transparency Strip */}
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-forest-100 bg-white px-4 py-3 text-xs text-slate-700 shadow-sm">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 shrink-0 text-forest" />
          <span className="font-semibold text-forest-900">{td.methodologyBadge}:</span>
          <span>{overview?.calculation_note ?? td.subtitle}</span>
        </div>
        {overview && (
          <span className="rounded-full bg-forest-50 px-2.5 py-1 text-[11px] font-bold text-forest-800">
            {overview.date_from} → {overview.date_to}
          </span>
        )}
      </div>

      {/* Filters Card */}
      <form
        onSubmit={handleApplyFilters}
        className="mm-card mb-6 grid grid-cols-1 gap-3 p-4 sm:grid-cols-2 lg:grid-cols-6"
        aria-label={td.applyFilters}
      >
        <div>
          <label htmlFor="demand-crop" className="mb-1 block text-xs font-semibold text-slate-600">
            {td.searchCropLabel}
          </label>
          <input
            id="demand-crop"
            type="text"
            value={cropQuery}
            onChange={(e) => setCropQuery(e.target.value)}
            placeholder={td.searchCropPlaceholder}
            className="mm-input min-h-[44px]"
          />
        </div>

        <div>
          <label
            htmlFor="demand-category"
            className="mb-1 block text-xs font-semibold text-slate-600"
          >
            {td.categoryLabel}
          </label>
          <select
            id="demand-category"
            value={selectedCategory}
            onChange={(e) => {
              setSelectedCategory(e.target.value);
              setAppliedCategory(e.target.value);
              setPage(1);
            }}
            className="mm-input min-h-[44px]"
          >
            <option value="">{td.allCategories}</option>
            {(data?.available_filters.categories ?? []).map((cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="demand-state" className="mb-1 block text-xs font-semibold text-slate-600">
            {td.stateLabel}
          </label>
          <select
            id="demand-state"
            value={selectedState}
            onChange={(e) => {
              setSelectedState(e.target.value);
              setAppliedState(e.target.value);
              setPage(1);
            }}
            className="mm-input min-h-[44px]"
          >
            <option value="">{td.allStates}</option>
            {(data?.available_filters.states ?? []).map((st) => (
              <option key={st} value={st}>
                {st}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="demand-district"
            className="mb-1 block text-xs font-semibold text-slate-600"
          >
            {td.districtLabel}
          </label>
          <select
            id="demand-district"
            value={selectedDistrict}
            onChange={(e) => {
              setSelectedDistrict(e.target.value);
              setAppliedDistrict(e.target.value);
              setPage(1);
            }}
            className="mm-input min-h-[44px]"
          >
            <option value="">{td.allDistricts}</option>
            {(data?.available_filters.districts ?? []).map((dist) => (
              <option key={dist} value={dist}>
                {dist}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="demand-period"
            className="mb-1 block text-xs font-semibold text-slate-600"
          >
            {td.periodLabel}
          </label>
          <select
            id="demand-period"
            value={periodDays}
            onChange={(e) => {
              setPeriodDays(Number(e.target.value));
              setPage(1);
            }}
            className="mm-input min-h-[44px]"
          >
            <option value={7}>{td.period7}</option>
            <option value={30}>{td.period30}</option>
            <option value={90}>{td.period90}</option>
            <option value={365}>{td.period365}</option>
          </select>
        </div>

        <div className="flex flex-col justify-between">
          <label htmlFor="demand-sort" className="mb-1 block text-xs font-semibold text-slate-600">
            {td.sortLabel}
          </label>
          <div className="flex gap-2">
            <select
              id="demand-sort"
              value={sortBy}
              onChange={(e) => {
                setSortBy(e.target.value as DemandSortBy);
                setPage(1);
              }}
              className="mm-input min-h-[44px] flex-1"
            >
              <option value="demand_score">{td.sortScore}</option>
              <option value="bids_desc">{td.sortBids}</option>
              <option value="orders_desc">{td.sortOrders}</option>
              <option value="price_desc">{td.sortPrice}</option>
              <option value="recent">{td.sortRecent}</option>
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 sm:col-span-2 lg:col-span-6">
          <button type="submit" className="mm-btn-primary text-xs">
            <Filter className="h-4 w-4" />
            <span>{td.applyFilters}</span>
          </button>
          <button type="button" onClick={handleResetFilters} className="mm-btn-secondary text-xs">
            <RotateCcw className="h-4 w-4" />
            <span>{td.resetFilters}</span>
          </button>
        </div>
      </form>

      {loading ? (
        <DashboardSkeleton />
      ) : error || !data || !overview ? (
        <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
          <AlertCircle className="h-8 w-8 text-red-600" />
          <p className="mt-3 text-sm font-bold text-slate-900">{error ?? td.errorTitle}</p>
          <button
            type="button"
            onClick={() => void loadInsights()}
            className="mm-btn-primary mt-4 text-xs"
          >
            <RefreshCw className="h-4 w-4" />
            <span>{td.retryBtn}</span>
          </button>
        </div>
      ) : (
        <div className="space-y-6">
          {/* KPI Summary Strip: Open Bid Intent strictly separate from Confirmed Orders */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label={td.qualifyingBuyersKpi}
              value={overview.qualifying_active_buyers}
              helperText={`${overview.registered_buyers_count} ${td.registeredBuyersKpi.toLowerCase()} • ${td.qualifyingBuyersHelper}`}
              icon={<Users className="h-5 w-5" />}
              accent="forest"
              isDemo={false}
            />
            <StatCard
              label={td.openBidsKpi}
              value={overview.open_bid_count}
              helperText={formatUnitVolumes(overview.bid_volume_by_unit, td.noBidSignal)}
              icon={<Gavel className="h-5 w-5" />}
              accent="gold"
              isDemo={false}
            />
            <StatCard
              label={td.confirmedOrdersKpi}
              value={overview.confirmed_order_count}
              helperText={formatUnitVolumes(overview.order_volume_by_unit, td.noOrderSignal)}
              icon={<PackageCheck className="h-5 w-5" />}
              accent="leaf"
              isDemo={false}
            />
            <StatCard
              label={td.matchingSupplyKpi}
              value={overview.eligible_supply_listings}
              helperText={td.listingsCountSuffix}
              icon={<Sprout className="h-5 w-5" />}
              accent="forest"
              isDemo={false}
            />
          </div>

          {/* Honest Insufficient Activity Banner if zero qualifying bids/orders */}
          {!overview.data_sufficient && (
            <EmptyState
              title={td.emptyInsufficientTitle}
              description={td.emptyInsufficientDesc}
              action={
                <Link to={ROUTES.FARMER.MARKETPLACE} className="mm-btn-secondary text-xs">
                  <Store className="h-4 w-4" />
                  <span>{td.openMarketplaceCta}</span>
                </Link>
              }
            />
          )}

          {/* Personalized Matches for Authenticated Farmer */}
          <section className="mm-card p-5" aria-labelledby="farmer-matches-heading">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2
                  id="farmer-matches-heading"
                  className="flex items-center gap-2 text-base font-bold text-forest-900"
                >
                  <TrendingUp className="h-4 w-4 text-forest" />
                  <span>{td.matchedTitle}</span>
                </h2>
                <p className="text-xs text-slate-500">{td.matchedSubtitle}</p>
              </div>
              <Link to={ROUTES.FARMER.CROPS} className="text-xs font-bold text-forest hover:underline">
                {t.nav.myCrops} →
              </Link>
            </div>

            {data.farmer_matches.length === 0 ? (
              <p className="rounded-xl bg-offwhite px-4 py-5 text-center text-xs text-slate-500">
                {td.emptyMatchesTitle} — {td.emptyMatchesDesc}
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
                {data.farmer_matches.map((match) => (
                  <div
                    key={`${match.crop_name}-${match.unit}`}
                    className="flex flex-col justify-between rounded-xl border border-forest-100 bg-offwhite/70 p-4"
                  >
                    <div>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="rounded-full bg-forest-100 px-2.5 py-0.5 text-[11px] font-bold text-forest-900">
                          {matchBadgeLabel(match.match_reason)}
                        </span>
                        <span className="text-xs font-bold text-slate-600">
                          {match.distinct_active_buyers} {td.buyersCountSuffix}
                        </span>
                      </div>
                      <h3 className="mt-2 text-base font-extrabold text-forest-900">
                        {match.crop_name}
                      </h3>
                      <p className="text-xs text-slate-500">
                        {match.category} • {match.unit}
                      </p>
                    </div>

                    <div className="mt-3 grid grid-cols-2 gap-2 border-t border-forest-100 pt-3 text-xs">
                      <div>
                        <p className="font-semibold text-slate-500">{td.openBidsCol}</p>
                        <p className="font-bold text-amber-700">
                          {match.open_bid_count} (
                          {Number(match.open_bid_quantity).toLocaleString('en-IN')} {match.unit})
                        </p>
                        {match.avg_bid_price !== null && (
                          <p className="text-[11px] text-slate-500">
                            ~{formatINR(Number(match.avg_bid_price))}/{match.unit}
                          </p>
                        )}
                      </div>
                      <div>
                        <p className="font-semibold text-slate-500">{td.confirmedOrdersCol}</p>
                        <p className="font-bold text-forest-800">
                          {match.confirmed_order_count} (
                          {Number(match.confirmed_order_quantity).toLocaleString('en-IN')}{' '}
                          {match.unit})
                        </p>
                        {match.avg_order_price !== null && (
                          <p className="text-[11px] text-slate-500">
                            ~{formatINR(Number(match.avg_order_price))}/{match.unit}
                          </p>
                        )}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Charts: Daily Trend & Popular Categories */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="mm-card min-w-0 p-5 lg:col-span-7">
              <h2 className="flex items-center gap-2 text-base font-bold text-forest-900">
                <Activity className="h-4 w-4 text-forest" />
                <span>{td.trendTitle}</span>
              </h2>
              <p className="mb-4 text-xs text-slate-500">{td.trendSubtitle}</p>

              {data.trend.length === 0 ? (
                <p className="rounded-xl bg-offwhite px-4 py-10 text-center text-xs text-slate-500">
                  {td.emptyInsufficientDesc}
                </p>
              ) : (
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={data.trend} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E7D5" />
                      <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#475569' }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#475569' }} />
                      <Tooltip
                        contentStyle={{
                          borderRadius: '12px',
                          borderColor: '#D2E7DC',
                          fontSize: '12px',
                        }}
                      />
                      <Legend wrapperStyle={{ fontSize: '12px' }} />
                      <Area
                        type="monotone"
                        dataKey="open_bid_count"
                        name={td.signalOpenBid}
                        stroke="#D97706"
                        fill="#FEF3C7"
                        strokeWidth={2}
                      />
                      <Area
                        type="monotone"
                        dataKey="confirmed_order_count"
                        name={td.signalConfirmedOrder}
                        stroke="#174D35"
                        fill="#D1FAE5"
                        strokeWidth={2}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="mm-card min-w-0 p-5 lg:col-span-5">
              <h2 className="flex items-center gap-2 text-base font-bold text-forest-900">
                <BarChart3 className="h-4 w-4 text-forest" />
                <span>{td.categoryChartTitle}</span>
              </h2>
              <p className="mb-4 text-xs text-slate-500">{td.categoryChartSubtitle}</p>

              {categoryChartData.length === 0 ? (
                <p className="rounded-xl bg-offwhite px-4 py-10 text-center text-xs text-slate-500">
                  {td.emptyInsufficientDesc}
                </p>
              ) : (
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={categoryChartData}
                      margin={{ top: 10, right: 12, left: 0, bottom: 0 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E7D5" />
                      <XAxis dataKey="category" tick={{ fontSize: 11, fill: '#475569' }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#475569' }} />
                      <Tooltip
                        contentStyle={{
                          borderRadius: '12px',
                          borderColor: '#D2E7DC',
                          fontSize: '12px',
                        }}
                      />
                      <Legend wrapperStyle={{ fontSize: '12px' }} />
                      <Bar
                        dataKey="openBids"
                        name={td.signalOpenBid}
                        fill="#D97706"
                        radius={[6, 6, 0, 0]}
                      />
                      <Bar
                        dataKey="confirmedOrders"
                        name={td.signalConfirmedOrder}
                        fill="#174D35"
                        radius={[6, 6, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>

          {/* Crop Demand Breakdown Table with Complete SQL Pagination */}
          <section className="mm-card overflow-hidden" aria-labelledby="crop-demand-table-heading">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-forest-100 px-5 py-4">
              <h2 id="crop-demand-table-heading" className="text-base font-bold text-forest-900">
                {td.cropTableTitle}
              </h2>
              <span className="text-xs font-semibold text-slate-500">
                {data.crop_demands.total} records • Page {data.crop_demands.page}/
                {data.crop_demands.total_pages}
              </span>
            </div>

            {data.crop_demands.items.length === 0 ? (
              <p className="px-5 py-8 text-center text-xs text-slate-500">
                {td.emptyInsufficientDesc}
              </p>
            ) : (
              <>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-offwhite text-[11px] font-bold uppercase text-slate-500">
                      <tr>
                        <th className="px-5 py-3">{td.cropCol}</th>
                        <th className="px-4 py-3">{td.openBidsCol}</th>
                        <th className="px-4 py-3">{td.confirmedOrdersCol}</th>
                        <th className="px-4 py-3 text-right">{td.buyersCol}</th>
                        <th className="px-5 py-3 text-right">{td.supplyCol}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-forest-100">
                      {data.crop_demands.items.map((row: CropDemandRow) => (
                        <tr
                          key={`${row.crop_name}-${row.variety}-${row.unit}`}
                          className="hover:bg-offwhite/60"
                        >
                          <td className="px-5 py-3.5">
                            <p className="font-bold text-forest-900">{row.crop_name}</p>
                            <p className="text-[11px] text-slate-500">
                              {row.category} • {row.variety} ({row.unit})
                            </p>
                          </td>
                          <td className="px-4 py-3.5">
                            {row.open_bid_count > 0 ? (
                              <div>
                                <p className="font-bold text-amber-800">
                                  {row.open_bid_count} •{' '}
                                  {Number(row.open_bid_quantity).toLocaleString('en-IN')}{' '}
                                  {row.unit}
                                </p>
                                {row.avg_bid_price !== null && (
                                  <p className="text-[11px] text-slate-500">
                                    Avg {formatINR(Number(row.avg_bid_price))}/{row.unit}
                                  </p>
                                )}
                              </div>
                            ) : (
                              <span className="text-slate-400">{td.noBidSignal}</span>
                            )}
                          </td>
                          <td className="px-4 py-3.5">
                            {row.confirmed_order_count > 0 ? (
                              <div>
                                <p className="font-bold text-forest-800">
                                  {row.confirmed_order_count} •{' '}
                                  {Number(row.confirmed_order_quantity).toLocaleString('en-IN')}{' '}
                                  {row.unit}
                                </p>
                                {row.avg_order_price !== null && (
                                  <p className="text-[11px] text-slate-500">
                                    Avg {formatINR(Number(row.avg_order_price))}/{row.unit}
                                  </p>
                                )}
                              </div>
                            ) : (
                              <span className="text-slate-400">{td.noOrderSignal}</span>
                            )}
                          </td>
                          <td className="px-4 py-3.5 text-right font-bold text-forest-900">
                            {row.distinct_active_buyers}
                          </td>
                          <td className="px-5 py-3.5 text-right">
                            <span className="font-bold text-slate-700">
                              {row.matching_supply_listings}
                            </span>
                            {row.demand_supply_ratio !== null && (
                              <p className="text-[11px] text-slate-500">
                                {row.demand_supply_ratio}x signal/lot
                              </p>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {data.crop_demands.total_pages > 1 && (
                  <div className="flex items-center justify-between border-t border-forest-100 px-5 py-3 text-xs">
                    <button
                      type="button"
                      disabled={page <= 1}
                      onClick={() => setPage((p) => Math.max(1, p - 1))}
                      className="mm-btn-secondary min-h-[38px] px-3 py-1.5 text-xs disabled:opacity-40"
                    >
                      Previous
                    </button>
                    <span className="font-semibold text-slate-600">
                      Page {data.crop_demands.page} of {data.crop_demands.total_pages}
                    </span>
                    <button
                      type="button"
                      disabled={page >= data.crop_demands.total_pages}
                      onClick={() => setPage((p) => Math.min(data.crop_demands.total_pages, p + 1))}
                      className="mm-btn-secondary min-h-[38px] px-3 py-1.5 text-xs disabled:opacity-40"
                    >
                      Next
                    </button>
                  </div>
                )}
              </>
            )}
          </section>

          {/* Location Distribution + Buyer Preferences */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <section className="mm-card p-5" aria-labelledby="loc-dist-heading">
              <h2
                id="loc-dist-heading"
                className="flex items-center gap-2 text-base font-bold text-forest-900"
              >
                <MapPin className="h-4 w-4 text-forest" />
                <span>{td.locationsTitle}</span>
              </h2>
              <p className="mb-4 text-xs text-slate-500">{td.locationsSubtitle}</p>

              {data.location_distribution.length === 0 ? (
                <p className="rounded-xl bg-offwhite px-4 py-6 text-center text-xs text-slate-500">
                  {td.emptyInsufficientDesc}
                </p>
              ) : (
                <div className="space-y-2.5">
                  {data.location_distribution.map((loc) => (
                    <div
                      key={`${loc.state}-${loc.district}`}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-forest-100 bg-offwhite/70 px-4 py-3 text-xs"
                    >
                      <div className="min-w-0">
                        <p className="font-bold text-forest-900">
                          {loc.district}, {loc.state}
                        </p>
                        {loc.top_crops.length > 0 && (
                          <p className="mt-0.5 text-[11px] text-slate-500">
                            {loc.top_crops.join(', ')}
                          </p>
                        )}
                      </div>
                      <div className="flex flex-wrap items-center gap-2 text-[11px] font-bold">
                        <span className="rounded-lg bg-amber-50 px-2 py-1 text-amber-800">
                          {loc.open_bid_count} {td.signalOpenBid}
                        </span>
                        <span className="rounded-lg bg-forest-100 px-2 py-1 text-forest-900">
                          {loc.confirmed_order_count} {td.signalConfirmedOrder}
                        </span>
                        <span className="rounded-lg bg-slate-100 px-2 py-1 text-slate-700">
                          {loc.registered_buyer_profiles || loc.distinct_active_buyers}{' '}
                          {td.buyersCountSuffix}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="mm-card p-5" aria-labelledby="pref-dist-heading">
              <h2
                id="pref-dist-heading"
                className="flex items-center gap-2 text-base font-bold text-forest-900"
              >
                <Users className="h-4 w-4 text-forest" />
                <span>{td.preferencesTitle}</span>
              </h2>
              <p className="mb-4 text-xs text-slate-500">{td.preferencesSubtitle}</p>

              {data.buyer_preferences.length === 0 ? (
                <p className="rounded-xl bg-offwhite px-4 py-6 text-center text-xs text-slate-500">
                  {td.emptyInsufficientDesc}
                </p>
              ) : (
                <div className="space-y-2.5">
                  {data.buyer_preferences.map((pref) => (
                    <div
                      key={pref.category}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-forest-100 bg-offwhite/70 px-4 py-3 text-xs"
                    >
                      <div>
                        <p className="font-bold text-forest-900">{pref.category}</p>
                        <p className="mt-0.5 text-[11px] text-slate-500">
                          {[...pref.business_types, ...pref.top_states].slice(0, 4).join(' • ') ||
                            td.anonymousBuyerLabel}
                        </p>
                      </div>
                      <span className="rounded-full bg-leaf-100 px-3 py-1 text-xs font-extrabold text-forest-900">
                        {pref.buyer_count} {td.buyersCountSuffix}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>

          {/* Recent Anonymized Buyer Activity */}
          <section className="mm-card p-5" aria-labelledby="recent-activity-heading">
            <h2
              id="recent-activity-heading"
              className="flex items-center gap-2 text-base font-bold text-forest-900"
            >
              <Clock className="h-4 w-4 text-forest" />
              <span>{td.recentTitle}</span>
            </h2>
            <p className="mb-4 text-xs text-slate-500">{td.recentSubtitle}</p>

            {data.recent_activity.length === 0 ? (
              <p className="rounded-xl bg-offwhite px-4 py-6 text-center text-xs text-slate-500">
                {td.emptyInsufficientDesc}
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {data.recent_activity.map((item, idx) => (
                  <div
                    key={`${item.signal_type}-${item.crop_name}-${item.occurred_at}-${idx}`}
                    className="flex items-center justify-between gap-3 rounded-xl border border-forest-100 bg-offwhite/70 p-3.5 text-xs"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`inline-flex rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                            item.signal_type === 'confirmed_order'
                              ? 'bg-forest-100 text-forest-900'
                              : 'bg-amber-100 text-amber-900'
                          }`}
                        >
                          {item.signal_type === 'confirmed_order'
                            ? td.signalConfirmedOrder
                            : td.signalOpenBid}
                        </span>
                        <span className="text-[11px] text-slate-500">
                          {item.district}, {item.state}
                        </span>
                        {item.buyer_business_type && (
                          <span className="text-[11px] font-medium text-slate-500">
                            • {item.buyer_business_type.replace('_', ' ')}
                          </span>
                        )}
                      </div>
                      <p className="mt-1 font-bold text-forest-900">
                        {item.crop_name} ({item.variety})
                      </p>
                      <p className="text-slate-600">
                        {Number(item.quantity).toLocaleString('en-IN')} {item.unit} •{' '}
                        {formatINR(Number(item.price_per_unit))}/{item.unit}
                      </p>
                    </div>
                    <Link
                      to={ROUTES.FARMER.ADD_CROP}
                      className="inline-flex shrink-0 items-center gap-1 text-xs font-bold text-forest hover:underline"
                    >
                      <span>{td.addMatchingCropCta}</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </DashboardLayout>
  );
};
