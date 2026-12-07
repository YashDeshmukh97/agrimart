import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  Calendar,
  CheckCircle2,
  MapPin,
  RefreshCw,
  RotateCcw,
  SlidersHorizontal,
} from 'lucide-react';
import { ApiError } from '../../api/client';
import {
  getMarketplaceCategories,
  getMarketplaceCrops,
  MarketplaceCategorySummary,
  MarketplaceCropCard,
  MarketplaceSortBy,
} from '../../api/marketplace';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { CropImage } from '../../components/ui/CropImage';
import { DemoDataBadge } from '../../components/ui/DemoDataBadge';
import { EmptyState } from '../../components/ui/EmptyState';
import { PageHeader } from '../../components/ui/PageHeader';
import { SearchBar } from '../../components/ui/SearchBar';
import { useLanguage } from '../../context/LanguageContext';
import { getMarketplaceDetailPath } from '../../routes/routeConfig';
import { formatINR } from '../../utils/formatters';

interface MarketplacePageProps {
  role: 'farmer' | 'buyer';
}

const DEFAULT_CATEGORIES = [
  'Vegetables',
  'Grains',
  'Pulses',
  'Fruits',
  'Oilseeds',
  'Spices',
  'Cash Crops',
];

const PAGE_SIZE = 9;

export const MarketplacePage: React.FC<MarketplacePageProps> = ({ role }) => {
  const { t } = useLanguage();
  const [searchParams, setSearchParams] = useSearchParams();

  // Synchronized filter state from URL query params
  const urlSearch = searchParams.get('search') ?? '';
  const urlCategory = searchParams.get('category') ?? 'all';
  const urlMinPrice = searchParams.get('min_price') ?? '';
  const urlMaxPrice = searchParams.get('max_price') ?? '';
  const urlMinQty = searchParams.get('min_quantity') ?? '';
  const urlMaxQty = searchParams.get('max_quantity') ?? '';
  const urlLocation = searchParams.get('location') ?? '';
  const urlHarvestFrom = searchParams.get('harvest_from') ?? '';
  const urlHarvestTo = searchParams.get('harvest_to') ?? '';
  const urlSortBy = (searchParams.get('sort_by') as MarketplaceSortBy) || 'newest';
  const urlPage = Math.max(1, Number(searchParams.get('page') ?? '1') || 1);

  const [searchInput, setSearchInput] = useState(urlSearch);
  const [locationInput, setLocationInput] = useState(urlLocation);
  const [filtersOpen, setFiltersOpen] = useState(true);

  const [items, setItems] = useState<MarketplaceCropCard[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [liveCategories, setLiveCategories] = useState<MarketplaceCategorySummary[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Sync local text inputs when URL changes externally (e.g. Reset Filters / browser back)
  useEffect(() => {
    setSearchInput(urlSearch);
  }, [urlSearch]);

  useEffect(() => {
    setLocationInput(urlLocation);
  }, [urlLocation]);

  const updateUrlParams = useCallback(
    (updates: Record<string, string | null>, resetPage = true) => {
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          for (const [k, v] of Object.entries(updates)) {
            if (v === null || v.trim() === '' || (k === 'category' && v === 'all')) {
              next.delete(k);
            } else {
              next.set(k, v.trim());
            }
          }
          if (resetPage) {
            next.delete('page');
          }
          return next;
        },
        { replace: true }
      );
    },
    [setSearchParams]
  );

  // Debounce free-text search -> URL
  useEffect(() => {
    const trimmed = searchInput.trim();
    if (trimmed === urlSearch.trim()) return;
    const timer = window.setTimeout(() => {
      updateUrlParams({ search: trimmed || null }, true);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [searchInput, urlSearch, updateUrlParams]);

  // Debounce location input -> URL
  useEffect(() => {
    const trimmed = locationInput.trim();
    if (trimmed === urlLocation.trim()) return;
    const timer = window.setTimeout(() => {
      updateUrlParams({ location: trimmed || null }, true);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [locationInput, urlLocation, updateUrlParams]);

  const rangeValidationError = useMemo(() => {
    const minP = urlMinPrice !== '' ? Number(urlMinPrice) : null;
    const maxP = urlMaxPrice !== '' ? Number(urlMaxPrice) : null;
    const minQ = urlMinQty !== '' ? Number(urlMinQty) : null;
    const maxQ = urlMaxQty !== '' ? Number(urlMaxQty) : null;

    if (
      (minP !== null && minP < 0) ||
      (maxP !== null && maxP < 0) ||
      (minQ !== null && minQ < 0) ||
      (maxQ !== null && maxQ < 0)
    ) {
      return t.marketplace.invalidNegative;
    }
    if (minP !== null && maxP !== null && minP > maxP) {
      return t.marketplace.invalidPriceRange;
    }
    if (minQ !== null && maxQ !== null && minQ > maxQ) {
      return t.marketplace.invalidQtyRange;
    }
    if (urlHarvestFrom && urlHarvestTo && urlHarvestFrom > urlHarvestTo) {
      return t.marketplace.invalidDateRange;
    }
    return null;
  }, [
    urlMinPrice,
    urlMaxPrice,
    urlMinQty,
    urlMaxQty,
    urlHarvestFrom,
    urlHarvestTo,
    t.marketplace,
  ]);

  const fetchMarketplace = useCallback(async () => {
    if (rangeValidationError) {
      setLoading(false);
      setError(rangeValidationError);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const [cropsRes, categoriesRes] = await Promise.all([
        getMarketplaceCrops({
          search: urlSearch || undefined,
          category: urlCategory !== 'all' ? urlCategory : undefined,
          min_price: urlMinPrice || undefined,
          max_price: urlMaxPrice || undefined,
          min_quantity: urlMinQty || undefined,
          max_quantity: urlMaxQty || undefined,
          location: urlLocation || undefined,
          harvest_from: urlHarvestFrom || undefined,
          harvest_to: urlHarvestTo || undefined,
          sort_by: urlSortBy,
          page: urlPage,
          page_size: PAGE_SIZE,
        }),
        getMarketplaceCategories(),
      ]);
      setItems(cropsRes.items);
      setTotal(cropsRes.total);
      setTotalPages(cropsRes.total_pages);
      setLiveCategories(categoriesRes);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.marketplace.loadError);
    } finally {
      setLoading(false);
    }
  }, [
    rangeValidationError,
    urlSearch,
    urlCategory,
    urlMinPrice,
    urlMaxPrice,
    urlMinQty,
    urlMaxQty,
    urlLocation,
    urlHarvestFrom,
    urlHarvestTo,
    urlSortBy,
    urlPage,
    t.marketplace.loadError,
  ]);

  useEffect(() => {
    void fetchMarketplace();
  }, [fetchMarketplace]);

  const handleResetFilters = () => {
    setSearchInput('');
    setLocationInput('');
    setSearchParams({}, { replace: true });
  };

  const categoryOptions = useMemo(() => {
    const merged = new Set(DEFAULT_CATEGORIES);
    for (const c of liveCategories) {
      merged.add(c.category);
    }
    return Array.from(merged);
  }, [liveCategories]);

  return (
    <DashboardLayout role={role}>
      <PageHeader
        title={t.marketplace.title}
        subtitle={
          role === 'buyer' ? t.marketplace.buyerSubtitle : t.marketplace.farmerSubtitle
        }
      />

      <div className="space-y-4">
        {/* Search & Sorting Toolbar */}
        <div className="mm-card p-4">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
            <SearchBar
              value={searchInput}
              onChange={setSearchInput}
              placeholder={t.marketplace.searchPlaceholder}
              className="flex-1"
            />

            <div className="flex flex-wrap items-center gap-2 sm:flex-nowrap">
              <div className="flex items-center gap-2">
                <label htmlFor="marketplace-sort" className="text-xs font-semibold text-slate-600">
                  {t.marketplace.sortByLabel}:
                </label>
                <select
                  id="marketplace-sort"
                  value={urlSortBy}
                  onChange={(e) => updateUrlParams({ sort_by: e.target.value }, true)}
                  className="mm-input min-w-[180px]"
                >
                  <option value="newest">{t.marketplace.sortNewest}</option>
                  <option value="oldest">{t.marketplace.sortOldest}</option>
                  <option value="price_asc">{t.marketplace.sortPriceAsc}</option>
                  <option value="price_desc">{t.marketplace.sortPriceDesc}</option>
                  <option value="quantity_desc">{t.marketplace.sortQtyDesc}</option>
                  <option value="quantity_asc">{t.marketplace.sortQtyAsc}</option>
                </select>
              </div>

              <button
                type="button"
                onClick={() => setFiltersOpen((prev) => !prev)}
                className="mm-btn-secondary shrink-0 px-3.5 py-2 text-xs"
              >
                <SlidersHorizontal className="h-4 w-4" />
                <span>{t.marketplace.filtersToggle}</span>
              </button>
            </div>
          </div>

          {/* Multi-filter Panel */}
          {filtersOpen && (
            <div className="mt-4 border-t border-slate-100 pt-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <label htmlFor="mp-category" className="mb-1 block text-xs font-semibold text-slate-600">
                    {t.marketplace.categoryLabel}
                  </label>
                  <select
                    id="mp-category"
                    value={urlCategory}
                    onChange={(e) => updateUrlParams({ category: e.target.value }, true)}
                    className="mm-input"
                  >
                    <option value="all">{t.marketplace.allCategories}</option>
                    {categoryOptions.map((cat) => (
                      <option key={cat} value={cat}>
                        {cat}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label htmlFor="mp-location" className="mb-1 block text-xs font-semibold text-slate-600">
                    {t.marketplace.locationLabel}
                  </label>
                  <input
                    id="mp-location"
                    type="text"
                    value={locationInput}
                    onChange={(e) => setLocationInput(e.target.value)}
                    placeholder={t.marketplace.locationPlaceholder}
                    className="mm-input"
                  />
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label htmlFor="mp-min-price" className="mb-1 block text-xs font-semibold text-slate-600">
                      {t.marketplace.minPriceLabel}
                    </label>
                    <input
                      id="mp-min-price"
                      type="number"
                      min="0"
                      step="0.01"
                      value={urlMinPrice}
                      onChange={(e) => updateUrlParams({ min_price: e.target.value }, true)}
                      placeholder="0"
                      className="mm-input"
                    />
                  </div>
                  <div>
                    <label htmlFor="mp-max-price" className="mb-1 block text-xs font-semibold text-slate-600">
                      {t.marketplace.maxPriceLabel}
                    </label>
                    <input
                      id="mp-max-price"
                      type="number"
                      min="0"
                      step="0.01"
                      value={urlMaxPrice}
                      onChange={(e) => updateUrlParams({ max_price: e.target.value }, true)}
                      placeholder="Any"
                      className="mm-input"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label htmlFor="mp-min-qty" className="mb-1 block text-xs font-semibold text-slate-600">
                      {t.marketplace.minQtyLabel}
                    </label>
                    <input
                      id="mp-min-qty"
                      type="number"
                      min="0"
                      step="0.001"
                      value={urlMinQty}
                      onChange={(e) => updateUrlParams({ min_quantity: e.target.value }, true)}
                      placeholder="0"
                      className="mm-input"
                    />
                  </div>
                  <div>
                    <label htmlFor="mp-max-qty" className="mb-1 block text-xs font-semibold text-slate-600">
                      {t.marketplace.maxQtyLabel}
                    </label>
                    <input
                      id="mp-max-qty"
                      type="number"
                      min="0"
                      step="0.001"
                      value={urlMaxQty}
                      onChange={(e) => updateUrlParams({ max_quantity: e.target.value }, true)}
                      placeholder="Any"
                      className="mm-input"
                    />
                  </div>
                </div>

                <div>
                  <label htmlFor="mp-harvest-from" className="mb-1 block text-xs font-semibold text-slate-600">
                    {t.marketplace.harvestFromLabel}
                  </label>
                  <input
                    id="mp-harvest-from"
                    type="date"
                    value={urlHarvestFrom}
                    onChange={(e) => updateUrlParams({ harvest_from: e.target.value }, true)}
                    className="mm-input"
                  />
                </div>

                <div>
                  <label htmlFor="mp-harvest-to" className="mb-1 block text-xs font-semibold text-slate-600">
                    {t.marketplace.harvestToLabel}
                  </label>
                  <input
                    id="mp-harvest-to"
                    type="date"
                    value={urlHarvestTo}
                    onChange={(e) => updateUrlParams({ harvest_to: e.target.value }, true)}
                    className="mm-input"
                  />
                </div>

                <div className="flex items-end sm:col-span-2">
                  <div className="flex w-full items-center justify-between gap-3 rounded-xl bg-offwhite px-3 py-2">
                    <span className="text-xs font-bold text-forest-900">
                      {total} {t.marketplace.resultsCount}
                    </span>
                    <button
                      type="button"
                      onClick={handleResetFilters}
                      className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-bold text-forest hover:bg-forest-100"
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                      <span>{t.marketplace.resetFilters}</span>
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Validation / API Error Banner */}
        {error ? (
          <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
            <AlertCircle className="h-8 w-8 text-red-600" />
            <p className="mt-3 text-sm font-bold text-slate-900">{error}</p>
            <div className="mt-4 flex flex-wrap justify-center gap-2">
              {rangeValidationError ? (
                <button type="button" onClick={handleResetFilters} className="mm-btn-primary">
                  <RotateCcw className="h-4 w-4" />
                  <span>{t.marketplace.resetFilters}</span>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => void fetchMarketplace()}
                  className="mm-btn-primary"
                >
                  <RefreshCw className="h-4 w-4" />
                  <span>{t.common.retry}</span>
                </button>
              )}
            </div>
          </div>
        ) : loading ? (
          /* Loading Skeleton Grid */
          <div className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3">
            {Array.from({ length: 6 }).map((_, idx) => (
              <div key={idx} className="mm-card overflow-hidden p-4">
                <div className="h-40 w-full animate-pulse rounded-xl bg-slate-200" />
                <div className="mt-4 h-4 w-2/3 animate-pulse rounded bg-slate-200" />
                <div className="mt-2 h-3 w-1/2 animate-pulse rounded bg-slate-100" />
                <div className="mt-6 h-8 w-full animate-pulse rounded-xl bg-slate-100" />
              </div>
            ))}
          </div>
        ) : items.length === 0 ? (
          <EmptyState
            title={t.marketplace.emptyTitle}
            description={t.marketplace.emptyDesc}
            action={
              <button type="button" onClick={handleResetFilters} className="mm-btn-primary">
                <RotateCcw className="h-4 w-4" />
                <span>{t.marketplace.resetFilters}</span>
              </button>
            }
          />
        ) : (
          <>
            {/* Crop Grid */}
            <div className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3">
              {items.map((crop) => (
                <div
                  key={crop.id}
                  className="mm-card flex flex-col justify-between overflow-hidden transition hover:shadow-elevated"
                >
                  <div>
                    <div className="relative">
                      <CropImage
                        src={crop.image_urls[0]}
                        alt={crop.crop_name}
                        category={crop.category}
                        className="h-44 w-full"
                      />
                      <div className="absolute left-3 top-3 flex flex-wrap gap-1.5">
                        <span className="rounded-lg bg-forest-900/85 px-2.5 py-1 text-xs font-bold text-white">
                          {crop.category} • {crop.quality_grade.toUpperCase()}
                        </span>
                      </div>
                      {crop.is_demo && (
                        <div className="absolute right-3 top-3">
                          <DemoDataBadge />
                        </div>
                      )}
                    </div>

                    <div className="p-5">
                      <h2 className="text-lg font-extrabold text-forest-900">
                        {crop.crop_name}
                        {crop.variety ? ` (${crop.variety})` : ''}
                      </h2>

                      <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-slate-600">
                        <span className="inline-flex items-center gap-1 font-semibold text-forest-900">
                          {crop.farmer.display_name}
                          {crop.farmer.verification_status === 'verified' && (
                            <CheckCircle2
                              className="h-3.5 w-3.5 text-leaf-600"
                              aria-label="Verified farmer"
                            />
                          )}
                        </span>
                        <span>•</span>
                        <span className="inline-flex items-center gap-1">
                          <MapPin className="h-3.5 w-3.5 text-leaf-600" />
                          {crop.district}, {crop.state}
                        </span>
                      </div>

                      {crop.description && (
                        <p className="mt-2.5 line-clamp-2 text-xs leading-relaxed text-slate-600">
                          {crop.description}
                        </p>
                      )}

                      <div className="mt-3 flex flex-wrap gap-3 text-[11px] text-slate-500">
                        <span className="inline-flex items-center gap-1">
                          <Calendar className="h-3 w-3 text-leaf-600" />
                          {t.marketplace.harvestDate}: {crop.harvest_date}
                        </span>
                        <span>
                          {t.marketplace.listedOn}:{' '}
                          {new Date(crop.created_at).toLocaleDateString('en-IN')}
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center justify-between border-t border-slate-100 bg-offwhite/60 px-5 py-3.5">
                    <div>
                      <p className="text-[11px] text-slate-500">{t.marketplace.askingPrice}</p>
                      <p className="text-base font-extrabold text-forest">
                        {formatINR(Number(crop.min_price_per_unit))}/{crop.unit}
                      </p>
                      <p className="text-xs text-slate-600">
                        {Number(crop.quantity)} {crop.unit} {t.marketplace.availableQty}
                      </p>
                    </div>
                    <Link
                      to={getMarketplaceDetailPath(role, crop.id)}
                      className="mm-btn-primary px-4 py-2 text-xs"
                    >
                      {t.marketplace.viewDetails}
                    </Link>
                  </div>
                </div>
              ))}
            </div>

            {/* Database Pagination Controls */}
            {totalPages > 1 && (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-forest-100 bg-white px-4 py-3 text-xs font-semibold text-slate-600">
                <span>
                  {t.marketplace.pageOf} {urlPage} {t.marketplace.of} {totalPages} ({total}{' '}
                  {t.marketplace.resultsCount})
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={urlPage <= 1}
                    onClick={() =>
                      updateUrlParams({ page: String(Math.max(1, urlPage - 1)) }, false)
                    }
                    className="min-h-[40px] rounded-xl border border-forest-200 px-3.5 py-1.5 font-bold text-forest disabled:opacity-40"
                  >
                    {t.marketplace.previous}
                  </button>
                  <button
                    type="button"
                    disabled={urlPage >= totalPages}
                    onClick={() =>
                      updateUrlParams({ page: String(Math.min(totalPages, urlPage + 1)) }, false)
                    }
                    className="min-h-[40px] rounded-xl border border-forest-200 px-3.5 py-1.5 font-bold text-forest disabled:opacity-40"
                  >
                    {t.marketplace.next}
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
