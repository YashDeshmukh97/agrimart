import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertCircle, Building2, Gavel, RefreshCw } from 'lucide-react';
import { BidSummary, getFarmerIncomingBids } from '../../api/bids';
import { ApiError } from '../../api/client';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { DataTable, TableColumn } from '../../components/ui/DataTable';
import { EmptyState } from '../../components/ui/EmptyState';
import { FilterPanel } from '../../components/ui/FilterPanel';
import { LiveSyncPill } from '../../components/ui/LiveSyncPill';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { PageHeader } from '../../components/ui/PageHeader';
import { SearchBar } from '../../components/ui/SearchBar';
import { useLanguage } from '../../context/LanguageContext';
import { useLivePolling } from '../../hooks/useLivePolling';
import { getFarmerBidDetailPath } from '../../routes/routeConfig';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

export const FarmerBidsPage: React.FC = () => {
  const { t } = useLanguage();

  const [bids, setBids] = useState<BidSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadBids = useCallback(async (silent = false) => {
    if (!silent) {
      setLoading(true);
      setError(null);
    }
    try {
      const res = await getFarmerIncomingBids({
        status: statusFilter !== 'all' ? statusFilter : undefined,
        search: search.trim() || undefined,
        page,
        page_size: 12,
      });
      setBids(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      if (!silent) {
        setError(err instanceof ApiError ? err.message : 'Unable to fetch incoming bids.');
      }
    } finally {
      if (!silent) {
        setLoading(false);
      }
    }
  }, [statusFilter, search, page]);

  const { lastUpdatedAt, isSyncing, markSynced } = useLivePolling(
    () => loadBids(true),
    { intervalMs: 20000, enabled: true }
  );

  useEffect(() => {
    void loadBids(false).then(() => markSynced());
  }, [loadBids, markSynced]);

  const columns: TableColumn<BidSummary>[] = [
    {
      key: 'buyer',
      header: 'Buyer',
      render: (row) => (
        <div>
          <p className="font-bold text-forest-900">{row.buyer.display_name}</p>
          {row.buyer.business_name && (
            <p className="inline-flex items-center gap-1 text-xs text-slate-500">
              <Building2 className="h-3 w-3 text-leaf-600" />
              <span>{row.buyer.business_name}</span>
            </p>
          )}
        </div>
      ),
    },
    {
      key: 'crop',
      header: 'Crop',
      render: (row) => (
        <div>
          <p className="font-bold text-forest-900">{row.crop.crop_name}</p>
          <p className="text-xs text-slate-500">
            {row.crop.variety || row.crop.category}
          </p>
        </div>
      ),
    },
    {
      key: 'offer',
      header: 'Offered Price',
      align: 'right',
      render: (row) => (
        <span className="font-extrabold text-forest">
          {formatINR(Number(row.offered_price_per_unit))}/{row.crop.unit}
        </span>
      ),
    },
    {
      key: 'qty',
      header: 'Quantity',
      render: (row) => `${Number(row.quantity_requested)} ${row.crop.unit}`,
    },
    {
      key: 'date',
      header: 'Date',
      render: (row) => new Date(row.updated_at).toLocaleDateString('en-IN'),
    },
    {
      key: 'status',
      header: 'Status',
      render: (row) => (
        <span
          className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(row.status)}`}
        >
          {formatStatusLabel(row.status)}
        </span>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (row) => (
        <Link
          to={getFarmerBidDetailPath(row.id)}
          className="inline-flex items-center gap-1 rounded-lg bg-forest px-3 py-1.5 text-xs font-bold text-white hover:bg-forest-800"
        >
          <Gavel className="h-3.5 w-3.5" />
          <span>{t.bidding.viewDetails}</span>
        </Link>
      ),
    },
  ];

  return (
    <DashboardLayout role="farmer">
      <PageHeader
        title={t.bidding.farmerBidsTitle}
        subtitle={t.bidding.farmerBidsSubtitle}
        actions={<LiveSyncPill lastUpdatedAt={lastUpdatedAt} isSyncing={isSyncing} />}
      />

      <div className="space-y-4">
        <SearchBar
          value={search}
          onChange={(val) => {
            setSearch(val);
            setPage(1);
          }}
          placeholder={t.bidding.searchFarmerPlaceholder}
        />

        <FilterPanel
          resultCount={total}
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
                { label: t.bidding.statusAll, value: 'all' },
                { label: t.bidding.statusPending, value: 'pending' },
                { label: t.bidding.statusCountered, value: 'countered' },
                { label: t.bidding.statusAccepted, value: 'accepted' },
                { label: t.bidding.statusRejected, value: 'rejected' },
                { label: t.bidding.statusWithdrawn, value: 'withdrawn' },
                { label: t.bidding.statusExpired, value: 'expired' },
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
            <button type="button" onClick={() => void loadBids()} className="mm-btn-primary mt-4">
              <RefreshCw className="h-4 w-4" />
              <span>{t.common.retry}</span>
            </button>
          </div>
        ) : bids.length === 0 ? (
          <EmptyState
            title={t.bidding.emptyFarmerTitle}
            description={t.bidding.emptyFarmerDesc}
          />
        ) : (
          <>
            <DataTable
              title={t.bidding.farmerBidsTitle}
              columns={columns}
              data={bids}
              rowKey={(row) => row.id}
            />

            {totalPages > 1 && (
              <div className="flex items-center justify-between rounded-2xl border border-forest-100 bg-white px-4 py-3 text-xs font-semibold text-slate-600">
                <span>
                  {t.marketplace.pageOf} {page} {t.marketplace.of} {totalPages} ({total})
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="rounded-xl border border-forest-200 px-3 py-1.5 font-bold text-forest disabled:opacity-40"
                  >
                    {t.marketplace.previous}
                  </button>
                  <button
                    type="button"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    className="rounded-xl border border-forest-200 px-3 py-1.5 font-bold text-forest disabled:opacity-40"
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
