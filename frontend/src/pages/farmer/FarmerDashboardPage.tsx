import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  Bot,
  FileText,
  Gavel,
  MapPin,
  PlusCircle,
  RefreshCw,
  ShieldCheck,
  Sprout,
  User,
  Wallet,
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
} from '../../api/crops';
import { getProfile, ProfileResponse } from '../../api/profile';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { DataTable, TableColumn } from '../../components/ui/DataTable';
import { EmptyState } from '../../components/ui/EmptyState';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { PageHeader } from '../../components/ui/PageHeader';
import { StatCard } from '../../components/ui/StatCard';
import { getFarmerBidDetailPath, ROUTES } from '../../routes/routeConfig';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

export const FarmerDashboardPage: React.FC = () => {
  const [summary, setSummary] = useState<FarmerDashboardSummary | null>(null);
  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [incomingBids, setIncomingBids] = useState<BidSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [summaryRes, profileRes, bidsRes] = await Promise.all([
        getFarmerDashboardSummary(),
        getProfile(),
        getFarmerIncomingBids({ page_size: 5 }),
      ]);
      setSummary(summaryRes);
      setProfile(profileRes);
      setIncomingBids(bidsRes.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load farmer dashboard.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const recentColumns: TableColumn<CropListing>[] = [
    {
      key: 'crop',
      header: 'Crop & Variety',
      render: (row) => (
        <div>
          <p className="font-bold text-forest-900">{row.crop_name}</p>
          <p className="text-xs text-slate-500">
            {row.variety || row.category} • Grade {row.quality_grade.toUpperCase()}
          </p>
        </div>
      ),
    },
    {
      key: 'qty',
      header: 'Quantity',
      render: (row) => `${Number(row.quantity)} ${row.unit}`,
    },
    {
      key: 'price',
      header: 'Min Price',
      align: 'right',
      render: (row) => (
        <span className="font-bold text-forest">
          {formatINR(Number(row.min_price_per_unit))}/{row.unit}
        </span>
      ),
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
      key: 'harvest',
      header: 'Harvest Date',
      render: (row) => row.harvest_date,
    },
  ];

  const chartData =
    summary?.category_breakdown.map((item) => ({
      category: item.category,
      estimatedValue: Number(item.estimated_value),
      listingCount: item.listing_count,
    })) ?? [];

  return (
    <DashboardLayout role="farmer">
      <PageHeader
        title="Farmer Dashboard"
        subtitle="Real-time farm profile summary, crop inventory KPIs, and harvest listing analytics."
        actions={
          <>
            <Link to={ROUTES.FARMER.ADD_CROP} className="mm-btn-primary">
              <PlusCircle className="h-4 w-4" />
              <span>Add Crop Listing</span>
            </Link>
            <Link to={ROUTES.FARMER.CROPS} className="mm-btn-secondary">
              <Sprout className="h-4 w-4" />
              <span>Manage My Crops</span>
            </Link>
            <Link to={ROUTES.FARMER.BIDS} className="mm-btn-gold">
              <Gavel className="h-4 w-4" />
              <span>Incoming Bids</span>
            </Link>
          </>
        }
      />

      {loading ? (
        <LoadingSpinner label="Loading live farmer dashboard..." />
      ) : error || !summary || !profile ? (
        <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
          <AlertCircle className="h-8 w-8 text-red-600" />
          <p className="mt-3 text-sm font-bold text-slate-900">
            {error ?? 'Dashboard data unavailable'}
          </p>
          <button type="button" onClick={() => void loadDashboard()} className="mm-btn-primary mt-4">
            <RefreshCw className="h-4 w-4" />
            <span>Retry</span>
          </button>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label="Active Crop Lots"
              value={summary.active_listings}
              helperText={`${summary.total_listings} total listings`}
              icon={<Sprout className="h-5 w-5" />}
              accent="forest"
              isDemo={false}
            />
            <StatCard
              label="Draft Listings"
              value={summary.draft_listings}
              helperText={`${summary.archived_or_sold_listings} archived / sold`}
              icon={<FileText className="h-5 w-5" />}
              accent="leaf"
              isDemo={false}
            />
            <StatCard
              label="Est. Active Value"
              value={formatINR(Number(summary.estimated_active_value))}
              helperText="Based on your active min ask"
              icon={<Wallet className="h-5 w-5" />}
              accent="gold"
              isDemo={false}
            />
            <StatCard
              label="Bids & Orders"
              value={`${summary.incoming_open_bids} / ${summary.active_orders_count}`}
              helperText={`${summary.active_pool_memberships} group pool links`}
              icon={<Gavel className="h-5 w-5" />}
              accent="forest"
              isDemo={false}
            />
          </div>

          <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Real Category Breakdown Chart */}
            <div className="mm-card p-5 lg:col-span-7">
              <div className="mb-4 flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-bold text-forest-900">
                    Active Crop Inventory Value by Category
                  </h2>
                  <p className="text-xs text-slate-500">
                    Computed in PostgreSQL from your active market-listed inventory
                  </p>
                </div>
              </div>

              {chartData.length === 0 ? (
                <EmptyState
                  title="No crop listings yet"
                  description="Add your first harvest listing to visualize your inventory breakdown across crop categories."
                  action={
                    <Link to={ROUTES.FARMER.ADD_CROP} className="mm-btn-primary">
                      <PlusCircle className="h-4 w-4" />
                      <span>Add First Crop</span>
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
                        formatter={(val: number) => [formatINR(val), 'Estimated Value']}
                        contentStyle={{
                          borderRadius: '12px',
                          borderColor: '#D2E7DC',
                          fontSize: '12px',
                        }}
                      />
                      <Bar
                        dataKey="estimatedValue"
                        name="Estimated Value (INR)"
                        fill="#174D35"
                        radius={[8, 8, 0, 0]}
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
                    <h2 className="text-base font-bold text-forest-900">Farm Profile Summary</h2>
                  </div>
                  <span
                    className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(profile.verification_status)}`}
                  >
                    <ShieldCheck className="h-3.5 w-3.5" />
                    <span>{formatStatusLabel(profile.verification_status)}</span>
                  </span>
                </div>

                <div className="mt-4 space-y-3 rounded-2xl border border-forest-100 bg-offwhite p-4 text-sm">
                  <div>
                    <p className="text-xs font-semibold text-slate-500">Farmer</p>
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
                      <p className="text-slate-500">Farm Size</p>
                      <p className="font-bold text-forest-900">
                        {profile.farmer_profile?.farm_size_acres
                          ? `${profile.farmer_profile.farm_size_acres} Acres`
                          : 'Not specified'}
                      </p>
                    </div>
                    <div>
                      <p className="text-slate-500">FPO / Cooperative</p>
                      <p className="font-bold text-forest-900">
                        {profile.farmer_profile?.fpo_name || 'Independent'}
                      </p>
                    </div>
                  </div>

                  <div className="border-t border-forest-100 pt-3">
                    <p className="text-xs text-slate-500">Primary Crops</p>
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
                      <p className="mt-1 text-xs text-slate-500">No primary crops added yet.</p>
                    )}
                  </div>
                </div>
              </div>

              <div className="mt-5 grid grid-cols-2 gap-2.5">
                <Link to={ROUTES.FARMER.PROFILE} className="mm-btn-secondary w-full text-xs">
                  Edit Farm Profile
                </Link>
                <Link to={ROUTES.FARMER.ASSISTANT} className="mm-btn-gold w-full text-xs">
                  <Bot className="h-4 w-4" />
                  <span>Kisan Sahayak</span>
                </Link>
              </div>
            </div>
          </div>

          <div className="mt-6">
            <DataTable
              title="Recent Crop Listings"
              columns={recentColumns}
              data={summary.recent_listings}
              rowKey={(row) => row.id}
              emptyTitle="No crop listings created yet"
              emptyDescription="Create your first crop listing to manage harvest inventory and pricing."
            />
          </div>

          <div className="mt-6">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-bold text-forest-900">Incoming Buyer Bids</h2>
              <Link to={ROUTES.FARMER.BIDS} className="text-xs font-bold text-forest hover:underline">
                View All Incoming Bids →
              </Link>
            </div>
            <DataTable
              title="Latest Incoming Price Offers"
              columns={[
                {
                  key: 'buyer',
                  header: 'Buyer',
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
                  header: 'Crop',
                  render: (row) => row.crop.crop_name,
                },
                {
                  key: 'offer',
                  header: 'Offered Price',
                  align: 'right',
                  render: (row) => (
                    <span className="font-bold text-forest">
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
                  key: 'action',
                  header: 'Negotiation',
                  align: 'right',
                  render: (row) => (
                    <Link
                      to={getFarmerBidDetailPath(row.id)}
                      className="rounded-lg bg-forest px-3 py-1.5 text-xs font-bold text-white hover:bg-forest-800"
                    >
                      Review
                    </Link>
                  ),
                },
              ]}
              data={incomingBids}
              rowKey={(row) => row.id}
              emptyTitle="No incoming bids yet"
              emptyDescription="Buyer price offers on your active crop listings will appear here."
            />
          </div>
        </>
      )}
    </DashboardLayout>
  );
};
