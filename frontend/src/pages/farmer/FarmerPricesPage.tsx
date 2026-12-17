import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  Bell,
  Building2,
  Loader2,
  MapPin,
  PauseCircle,
  PlayCircle,
  PlusCircle,
  RefreshCw,
  RotateCcw,
  Trash2,
} from 'lucide-react';
import { ApiError } from '../../api/client';
import {
  AlertCondition,
  createPriceAlert,
  deletePriceAlert,
  getMandiPriceSummary,
  listMandis,
  listMandiPrices,
  listMyPriceAlerts,
  MandiItem,
  MandiPriceItem,
  MandiPriceSortBy,
  MandiPriceSummary,
  PriceAlertItem,
  updatePriceAlert,
} from '../../api/mandis';
import { MandiComparisonBarChart, MandiPriceTrendChart } from '../../components/charts/MandiPriceCharts';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { DataTable, TableColumn } from '../../components/ui/DataTable';
import { EmptyState } from '../../components/ui/EmptyState';
import { FreshnessBadge } from '../../components/ui/FreshnessBadge';
import { PageHeader } from '../../components/ui/PageHeader';
import { DashboardSkeleton } from '../../components/ui/Skeleton';
import { StatCard } from '../../components/ui/StatCard';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { formatINR } from '../../utils/formatters';

export const FarmerPricesPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();

  const [cropFilter, setCropFilter] = useState('');
  const [mandiFilter, setMandiFilter] = useState('');
  const [districtFilter, setDistrictFilter] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [verifiedOnly, setVerifiedOnly] = useState(true);
  const [sortBy, setSortBy] = useState<MandiPriceSortBy>('date_desc');
  const [page, setPage] = useState(1);

  const [summary, setSummary] = useState<MandiPriceSummary | null>(null);
  const [prices, setPrices] = useState<MandiPriceItem[]>([]);
  const [pricesTotal, setPricesTotal] = useState(0);
  const [pricesTotalPages, setPricesTotalPages] = useState(1);
  const [mandis, setMandis] = useState<MandiItem[]>([]);
  const [alerts, setAlerts] = useState<PriceAlertItem[]>([]);
  const [triggerNote, setTriggerNote] = useState<string>('');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Price Alert Form state
  const [alertCrop, setAlertCrop] = useState('');
  const [alertMandiId, setAlertMandiId] = useState('');
  const [alertCondition, setAlertCondition] = useState<AlertCondition>('above');
  const [alertTargetPrice, setAlertTargetPrice] = useState('');
  const [alertNote, setAlertNote] = useState('');
  const [savingAlert, setSavingAlert] = useState(false);
  const [alertBusyId, setAlertBusyId] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [summaryRes, pricesRes, mandisRes, alertsRes] = await Promise.all([
        getMandiPriceSummary({
          crop_name: cropFilter || undefined,
          district: districtFilter || undefined,
          include_demo: !verifiedOnly,
        }),
        listMandiPrices({
          crop_name: cropFilter || undefined,
          mandi_name: mandiFilter || undefined,
          district: districtFilter || undefined,
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
          include_demo: !verifiedOnly,
          sort_by: sortBy,
          page,
          page_size: 10,
        }),
        listMandis({
          search: mandiFilter || undefined,
          district: districtFilter || undefined,
          is_active: true,
          page_size: 12,
        }),
        listMyPriceAlerts(),
      ]);

      setSummary(summaryRes);
      setPrices(pricesRes.items);
      setPricesTotal(pricesRes.total);
      setPricesTotalPages(pricesRes.total_pages);
      setMandis(mandisRes.items);
      setAlerts(alertsRes.items);
      setTriggerNote(alertsRes.trigger_status_note);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load mandi intelligence.');
    } finally {
      setLoading(false);
    }
  }, [cropFilter, mandiFilter, districtFilter, dateFrom, dateTo, verifiedOnly, sortBy, page]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleResetFilters = () => {
    setCropFilter('');
    setMandiFilter('');
    setDistrictFilter('');
    setDateFrom('');
    setDateTo('');
    setSortBy('date_desc');
    setPage(1);
  };

  const handleCreateAlert = async (e: React.FormEvent) => {
    e.preventDefault();
    const numericPrice = Number(alertTargetPrice);
    if (!alertCrop.trim() || !Number.isFinite(numericPrice) || numericPrice <= 0) {
      showToast({
        type: 'error',
        title: t.mandi.alertsTitle,
        description: 'Enter a valid crop name and positive target price.',
      });
      return;
    }
    setSavingAlert(true);
    try {
      const created = await createPriceAlert({
        crop_name: alertCrop.trim(),
        mandi_id: alertMandiId || null,
        condition: alertCondition,
        target_price: numericPrice,
        note: alertNote.trim() || null,
      });
      setAlerts((prev) => [created, ...prev]);
      setAlertCrop('');
      setAlertMandiId('');
      setAlertTargetPrice('');
      setAlertNote('');
      showToast({
        type: 'success',
        title: t.mandi.alertsTitle,
        description: `${created.crop_name} (${created.condition} ${formatINR(Number(created.target_price))})`,
      });
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Alert Failed',
        description: err instanceof ApiError ? err.message : 'Unable to save alert.',
      });
    } finally {
      setSavingAlert(false);
    }
  };

  const handleToggleAlert = async (alert: PriceAlertItem) => {
    setAlertBusyId(alert.id);
    try {
      const updated = await updatePriceAlert(alert.id, { is_active: !alert.is_active });
      setAlerts((prev) => prev.map((item) => (item.id === updated.id ? updated : item)));
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Update Failed',
        description: err instanceof ApiError ? err.message : 'Unable to update alert.',
      });
    } finally {
      setAlertBusyId(null);
    }
  };

  const handleDeleteAlert = async (alertId: string) => {
    setAlertBusyId(alertId);
    try {
      await deletePriceAlert(alertId);
      setAlerts((prev) => prev.filter((item) => item.id !== alertId));
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Delete Failed',
        description: err instanceof ApiError ? err.message : 'Unable to delete alert.',
      });
    } finally {
      setAlertBusyId(null);
    }
  };

  const freshnessLabel = (status?: string): string => {
    switch (status) {
      case 'FRESH':
        return t.mandi.freshnessFresh;
      case 'RECENT':
        return t.mandi.freshnessRecent;
      case 'STALE':
        return t.mandi.freshnessStale;
      case 'DEMO':
        return t.common.demoData;
      default:
        return t.mandi.freshnessUnavailable;
    }
  };

  const movementByRowId = useMemo(() => {
    const map = new Map<string, number | null>();
    const grouped = new Map<string, MandiPriceItem[]>();
    for (const item of prices) {
      const key = `${item.crop_name.toLowerCase()}::${item.mandi_name.toLowerCase()}`;
      const list = grouped.get(key) ?? [];
      list.push(item);
      grouped.set(key, list);
    }
    for (const list of grouped.values()) {
      const sorted = [...list].sort((a, b) => a.recorded_date.localeCompare(b.recorded_date));
      for (let i = 0; i < sorted.length; i++) {
        if (i === 0) {
          map.set(sorted[i].id, null);
        } else {
          const prev = Number(sorted[i - 1].modal_price);
          const curr = Number(sorted[i].modal_price);
          if (prev > 0 && Number.isFinite(curr)) {
            map.set(sorted[i].id, ((curr - prev) / prev) * 100);
          } else {
            map.set(sorted[i].id, null);
          }
        }
      }
    }
    // Fallback to summary.trend if only 1 row is on the current page for a crop
    const trendPoints = summary?.trend ?? [];
    if (trendPoints.length >= 2) {
      for (const item of prices) {
        if (map.get(item.id) !== null) continue;
        const matching = trendPoints.filter(
          (tp) => tp.crop_name.toLowerCase() === item.crop_name.toLowerCase()
        );
        const idx = matching.findIndex((tp) => tp.recorded_date === item.recorded_date);
        if (idx > 0) {
          const prev = Number(matching[idx - 1].modal_price);
          const curr = Number(matching[idx].modal_price);
          if (prev > 0 && Number.isFinite(curr)) {
            map.set(item.id, ((curr - prev) / prev) * 100);
          }
        }
      }
    }
    return map;
  }, [prices, summary?.trend]);

  const columns: TableColumn<MandiPriceItem>[] = [
    {
      key: 'recorded_date',
      header: t.mandi.recordedLabel,
      render: (row) => (
        <div>
          <p className="font-semibold text-forest-900">{row.recorded_date}</p>
          <p className="text-[11px] text-slate-500">{row.source}</p>
        </div>
      ),
    },
    {
      key: 'mandi',
      header: t.mandi.mandiFilterLabel,
      render: (row) => (
        <div>
          <p className="font-bold text-forest-900">{row.mandi_name}</p>
          <p className="text-xs text-slate-500">
            {row.district}, {row.state}
          </p>
        </div>
      ),
    },
    {
      key: 'crop',
      header: t.mandi.cropFilterLabel,
      render: (row) => (
        <button
          type="button"
          onClick={() => {
            setCropFilter(row.crop_name);
            setPage(1);
          }}
          title={t.mandi.selectCropHint}
          className="text-left group"
        >
          <p className="font-bold text-slate-900 group-hover:text-forest group-hover:underline">
            {row.crop_name}
          </p>
          <p className="text-xs text-slate-500">
            {row.variety} • {row.unit}
          </p>
        </button>
      ),
    },
    {
      key: 'min',
      header: t.mandi.minPriceLabel,
      align: 'right',
      render: (row) => formatINR(Number(row.min_price)),
    },
    {
      key: 'modal',
      header: t.mandi.modalPriceLabel,
      align: 'right',
      render: (row) => (
        <span className="font-extrabold text-forest">{formatINR(Number(row.modal_price))}</span>
      ),
    },
    {
      key: 'max',
      header: t.mandi.maxPriceLabel,
      align: 'right',
      render: (row) => formatINR(Number(row.max_price)),
    },
    {
      key: 'movement',
      header: t.mandi.movementLabel,
      align: 'right',
      render: (row) => {
        const pct = movementByRowId.get(row.id) ?? null;
        if (pct === null) {
          return (
            <span className="inline-flex rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-semibold text-slate-500">
              {t.mandi.noMovement}
            </span>
          );
        }
        if (pct > 0.05) {
          return (
            <span className="inline-flex rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-bold text-emerald-700">
              ↑ +{pct.toFixed(1)}%
            </span>
          );
        }
        if (pct < -0.05) {
          return (
            <span className="inline-flex rounded-full border border-red-200 bg-red-50 px-2 py-0.5 text-[11px] font-bold text-red-700">
              ↓ {pct.toFixed(1)}%
            </span>
          );
        }
        return (
          <span className="inline-flex rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-semibold text-slate-600">
            {t.mandi.noMovement}
          </span>
        );
      },
    },
    {
      key: 'freshness',
      header: t.mandi.freshnessLabel,
      render: (row) => <FreshnessBadge status={row.freshness_status} ageDays={row.age_days} />,
    },
  ];

  return (
    <DashboardLayout role="farmer">
      <PageHeader
        title={t.mandi.title}
        subtitle={t.mandi.subtitle}
        actions={
          <button
            type="button"
            onClick={() => void loadAll()}
            className="mm-btn-secondary text-xs"
            disabled={loading}
          >
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
            <span>{t.admin.refresh}</span>
          </button>
        }
      />

      {loading && !summary ? (
        <DashboardSkeleton />
      ) : error ? (
        <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
          <AlertCircle className="h-8 w-8 text-red-600" />
          <p className="mt-3 text-sm font-bold text-slate-900">{error}</p>
          <button type="button" onClick={() => void loadAll()} className="mm-btn-primary mt-4">
            <RefreshCw className="h-4 w-4" />
            <span>{t.common.retry}</span>
          </button>
        </div>
      ) : (
        <div className="space-y-6">
          {/* Summary Stats */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label={t.mandi.directoryTitle}
              value={summary?.total_mandis ?? 0}
              helperText={t.mandi.directorySubtitle}
              icon={<Building2 className="h-5 w-5" />}
              accent="forest"
              isDemo={false}
            />
            <StatCard
              label={t.mandi.pricesTableTitle}
              value={summary?.verified_price_records ?? 0}
              helperText={`${summary?.total_price_records ?? 0} / ${t.mandi.pricesTableTitle}`}
              icon={<MapPin className="h-5 w-5" />}
              accent="leaf"
              isDemo={false}
            />
            <StatCard
              label={t.mandi.freshnessLabel}
              value={freshnessLabel(summary?.freshness_status)}
              helperText={summary?.latest_recorded_date ?? t.mandi.benchmarkUnavailableTitle}
              icon={<RefreshCw className="h-5 w-5" />}
              accent="gold"
              isDemo={summary?.freshness_status === 'DEMO'}
            />
            <StatCard
              label={t.mandi.alertsTitle}
              value={alerts.length}
              helperText={t.mandi.alertsSubtitle}
              icon={<Bell className="h-5 w-5" />}
              accent="forest"
              isDemo={false}
            />
          </div>

          {/* Real Charts (never invent sample data when DB is empty) */}
          <div className="space-y-2">
            <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
              <MandiPriceTrendChart data={summary?.trend ?? []} />
              <MandiComparisonBarChart data={summary?.comparison ?? []} />
            </div>
            <p className="text-[11px] text-slate-500">{t.mandi.storedRecordsNote}</p>
          </div>

          {/* Search & Practical Filter Toolbar */}
          <div className="mm-card p-4">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
              <div>
                <label htmlFor="mp-crop" className="mb-1 block text-xs font-semibold text-slate-600">
                  {t.mandi.cropFilterLabel}
                </label>
                <input
                  id="mp-crop"
                  type="text"
                  value={cropFilter}
                  onChange={(e) => {
                    setCropFilter(e.target.value);
                    setPage(1);
                  }}
                  placeholder="Onion, Wheat..."
                  className="mm-input"
                />
              </div>
              <div>
                <label htmlFor="mp-mandi" className="mb-1 block text-xs font-semibold text-slate-600">
                  {t.mandi.mandiFilterLabel}
                </label>
                <input
                  id="mp-mandi"
                  type="text"
                  value={mandiFilter}
                  onChange={(e) => {
                    setMandiFilter(e.target.value);
                    setPage(1);
                  }}
                  placeholder="Lasalgaon, Pune..."
                  className="mm-input"
                />
              </div>
              <div>
                <label htmlFor="mp-dist" className="mb-1 block text-xs font-semibold text-slate-600">
                  {t.mandi.districtFilterLabel}
                </label>
                <input
                  id="mp-dist"
                  type="text"
                  value={districtFilter}
                  onChange={(e) => {
                    setDistrictFilter(e.target.value);
                    setPage(1);
                  }}
                  placeholder="Nashik..."
                  className="mm-input"
                />
              </div>
              <div>
                <label htmlFor="mp-from" className="mb-1 block text-xs font-semibold text-slate-600">
                  {t.mandi.dateFromLabel}
                </label>
                <input
                  id="mp-from"
                  type="date"
                  value={dateFrom}
                  onChange={(e) => {
                    setDateFrom(e.target.value);
                    setPage(1);
                  }}
                  className="mm-input"
                />
              </div>
              <div>
                <label htmlFor="mp-to" className="mb-1 block text-xs font-semibold text-slate-600">
                  {t.mandi.dateToLabel}
                </label>
                <input
                  id="mp-to"
                  type="date"
                  value={dateTo}
                  onChange={(e) => {
                    setDateTo(e.target.value);
                    setPage(1);
                  }}
                  className="mm-input"
                />
              </div>
              <div>
                <label htmlFor="mp-sort" className="mb-1 block text-xs font-semibold text-slate-600">
                  {t.mandi.sortByLabel}
                </label>
                <select
                  id="mp-sort"
                  value={sortBy}
                  onChange={(e) => {
                    setSortBy(e.target.value as MandiPriceSortBy);
                    setPage(1);
                  }}
                  className="mm-input"
                >
                  <option value="date_desc">{t.mandi.sortNewest}</option>
                  <option value="date_asc">{t.mandi.sortOldest}</option>
                  <option value="modal_desc">{t.mandi.sortModalDesc}</option>
                  <option value="modal_asc">{t.mandi.sortModalAsc}</option>
                </select>
              </div>
            </div>

            <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3 text-xs">
              <label className="inline-flex cursor-pointer items-center gap-2 font-semibold text-forest-900">
                <input
                  type="checkbox"
                  checked={verifiedOnly}
                  onChange={(e) => {
                    setVerifiedOnly(e.target.checked);
                    setPage(1);
                  }}
                  className="h-4 w-4 rounded border-slate-300 text-forest focus:ring-forest"
                />
                <span>{t.mandi.verifiedOnlyToggle}</span>
              </label>

              <button
                type="button"
                onClick={handleResetFilters}
                className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 font-bold text-forest hover:bg-forest-50"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                <span>{t.common.reset}</span>
              </button>
            </div>
          </div>

          {/* Price Table */}
          {prices.length === 0 ? (
            <EmptyState
              title={t.mandi.emptyPricesTitle}
              description={t.mandi.emptyPricesDesc}
              action={
                <button type="button" onClick={handleResetFilters} className="mm-btn-secondary">
                  <RotateCcw className="h-4 w-4" />
                  <span>{t.common.reset}</span>
                </button>
              }
            />
          ) : (
            <div className="space-y-3">
              <DataTable
                title={t.mandi.pricesTableTitle}
                columns={columns}
                data={prices}
                rowKey={(row) => row.id}
              />
              {pricesTotalPages > 1 && (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-forest-100 bg-white px-4 py-3 text-xs font-semibold text-slate-600">
                  <span>
                    {t.admin.pageOf} {page} / {pricesTotalPages} ({pricesTotal})
                  </span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={page <= 1}
                      onClick={() => setPage((p) => Math.max(1, p - 1))}
                      className="rounded-xl border border-forest-200 px-3 py-1.5 font-bold text-forest disabled:opacity-40"
                    >
                      {t.admin.previous}
                    </button>
                    <button
                      type="button"
                      disabled={page >= pricesTotalPages}
                      onClick={() => setPage((p) => Math.min(pricesTotalPages, p + 1))}
                      className="rounded-xl border border-forest-200 px-3 py-1.5 font-bold text-forest disabled:opacity-40"
                    >
                      {t.admin.next}
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Mandi Directory & Price Alerts Split */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Mandi Directory */}
            <div className="mm-card p-5 lg:col-span-5">
              <h2 className="text-base font-extrabold text-forest-900">
                {t.mandi.directoryTitle}
              </h2>
              <p className="text-xs text-slate-500">{t.mandi.directorySubtitle}</p>

              {mandis.length === 0 ? (
                <div className="mt-4">
                  <EmptyState
                    title={t.mandi.emptyDirectoryTitle}
                    description={t.mandi.emptyDirectoryDesc}
                  />
                </div>
              ) : (
                <ul className="mt-4 space-y-2.5">
                  {mandis.map((m) => (
                    <li
                      key={m.id}
                      className="flex items-center justify-between gap-2 rounded-xl border border-forest-100 bg-offwhite/70 p-3 text-xs"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-bold text-forest-900">{m.name}</p>
                        <p className="text-slate-600">
                          {m.district}, {m.state} • {m.operating_days}
                        </p>
                      </div>
                      {m.market_code && (
                        <span className="shrink-0 rounded-lg bg-forest-50 px-2 py-0.5 font-mono text-[11px] font-semibold text-forest">
                          {m.market_code}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </div>

            {/* Price Alerts Manager */}
            <div className="mm-card p-5 lg:col-span-7">
              <div className="flex items-center gap-2">
                <Bell className="h-5 w-5 text-gold-600" />
                <div>
                  <h2 className="text-base font-extrabold text-forest-900">
                    {t.mandi.alertsTitle}
                  </h2>
                  <p className="text-xs text-slate-500">{t.mandi.alertsSubtitle}</p>
                </div>
              </div>

              <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs font-medium text-amber-900">
                {t.mandi.alertsManualNotice || triggerNote}
              </div>

              <form onSubmit={(e) => void handleCreateAlert(e)} className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label htmlFor="al-crop" className="mb-1 block text-xs font-semibold text-slate-600">
                    {t.mandi.alertCropLabel}
                  </label>
                  <input
                    id="al-crop"
                    type="text"
                    value={alertCrop}
                    onChange={(e) => setAlertCrop(e.target.value)}
                    placeholder="Onion"
                    className="mm-input"
                    required
                  />
                </div>
                <div>
                  <label htmlFor="al-mandi" className="mb-1 block text-xs font-semibold text-slate-600">
                    {t.mandi.alertMandiLabel}
                  </label>
                  <select
                    id="al-mandi"
                    value={alertMandiId}
                    onChange={(e) => setAlertMandiId(e.target.value)}
                    className="mm-input"
                  >
                    <option value="">{t.mandi.alertAllMandis}</option>
                    {mandis.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.name} ({m.district})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="al-cond" className="mb-1 block text-xs font-semibold text-slate-600">
                    {t.mandi.alertConditionLabel}
                  </label>
                  <select
                    id="al-cond"
                    value={alertCondition}
                    onChange={(e) => setAlertCondition(e.target.value as AlertCondition)}
                    className="mm-input"
                  >
                    <option value="above">{t.mandi.alertConditionAbove}</option>
                    <option value="below">{t.mandi.alertConditionBelow}</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="al-price" className="mb-1 block text-xs font-semibold text-slate-600">
                    {t.mandi.alertTargetPriceLabel}
                  </label>
                  <input
                    id="al-price"
                    type="number"
                    min="1"
                    step="0.01"
                    value={alertTargetPrice}
                    onChange={(e) => setAlertTargetPrice(e.target.value)}
                    placeholder="2500"
                    className="mm-input"
                    required
                  />
                </div>
                <div className="sm:col-span-2 flex flex-col gap-2 sm:flex-row">
                  <input
                    type="text"
                    value={alertNote}
                    onChange={(e) => setAlertNote(e.target.value)}
                    placeholder={t.mandi.alertNoteLabel}
                    className="mm-input flex-1"
                  />
                  <button
                    type="submit"
                    disabled={savingAlert}
                    className="mm-btn-primary shrink-0 text-xs"
                  >
                    {savingAlert ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <PlusCircle className="h-4 w-4" />
                    )}
                    <span>{t.mandi.createAlertBtn}</span>
                  </button>
                </div>
              </form>

              <div className="mt-5 space-y-2.5">
                {alerts.length === 0 ? (
                  <p className="rounded-xl bg-offwhite px-4 py-5 text-center text-xs text-slate-500">
                    {t.mandi.emptyAlerts}
                  </p>
                ) : (
                  alerts.map((alert) => (
                    <div
                      key={alert.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-forest-100 bg-offwhite/70 p-3 text-xs"
                    >
                      <div>
                        <p className="font-bold text-forest-900">
                          {alert.crop_name}
                          {alert.mandi_name ? ` • ${alert.mandi_name}` : ''}
                        </p>
                        <p className="text-slate-600">
                          {alert.condition === 'above'
                            ? t.mandi.alertConditionAbove
                            : t.mandi.alertConditionBelow}
                          : <strong>{formatINR(Number(alert.target_price))}</strong>
                          {alert.note ? ` — ${alert.note}` : ''}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          disabled={alertBusyId === alert.id}
                          onClick={() => void handleToggleAlert(alert)}
                          className="inline-flex items-center gap-1 rounded-lg border border-forest-200 bg-white px-2.5 py-1 font-bold text-forest hover:bg-forest-50"
                        >
                          {alert.is_active ? (
                            <>
                              <PauseCircle className="h-3.5 w-3.5" />
                              <span>{t.mandi.pauseAlertBtn}</span>
                            </>
                          ) : (
                            <>
                              <PlayCircle className="h-3.5 w-3.5" />
                              <span>{t.mandi.resumeAlertBtn}</span>
                            </>
                          )}
                        </button>
                        <button
                          type="button"
                          disabled={alertBusyId === alert.id}
                          onClick={() => void handleDeleteAlert(alert.id)}
                          aria-label={t.mandi.deleteAlertBtn}
                          className="rounded-lg border border-red-200 bg-red-50 p-1.5 text-red-700 hover:bg-red-100"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </DashboardLayout>
  );
};
