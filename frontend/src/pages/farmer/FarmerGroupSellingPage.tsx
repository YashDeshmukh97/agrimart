import React, { useMemo, useState } from 'react';
import { Calendar, MapPin, Users } from 'lucide-react';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { DemoDataBadge } from '../../components/ui/DemoDataBadge';
import { EmptyState } from '../../components/ui/EmptyState';
import { FilterPanel } from '../../components/ui/FilterPanel';
import { Modal } from '../../components/ui/Modal';
import { PageHeader } from '../../components/ui/PageHeader';
import { SearchBar } from '../../components/ui/SearchBar';
import { demoGroupPools } from '../../data/demoData';
import { DemoGroupPool } from '../../types';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

export const FarmerGroupSellingPage: React.FC = () => {
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [selectedPool, setSelectedPool] = useState<DemoGroupPool | null>(null);

  const filteredPools = useMemo(() => {
    return demoGroupPools.filter((pool) => {
      const q = search.trim().toLowerCase();
      const matchesQuery =
        !q ||
        pool.title.toLowerCase().includes(q) ||
        pool.cropName.toLowerCase().includes(q) ||
        pool.district.toLowerCase().includes(q);
      const matchesStatus = statusFilter === 'all' || pool.status === statusFilter;
      return matchesQuery && matchesStatus;
    });
  }, [search, statusFilter]);

  return (
    <DashboardLayout role="farmer">
      <PageHeader
        title="Group Selling Pools"
        subtitle="Pool produce collectively with neighboring farmers to attract bulk buyers and stronger pricing."
        showDemoBadge
      />

      <div className="space-y-4">
        <SearchBar value={search} onChange={setSearch} placeholder="Search pools by crop, title, or district..." />

        <FilterPanel
          resultCount={filteredPools.length}
          onReset={() => {
            setSearch('');
            setStatusFilter('all');
          }}
          fields={[
            {
              key: 'status',
              label: 'Pool Status',
              value: statusFilter,
              onChange: setStatusFilter,
              options: [
                { label: 'All Statuses', value: 'all' },
                { label: 'Open for Farmers', value: 'open' },
                { label: 'Bidding Active', value: 'bidding' },
              ],
            },
          ]}
        />

        {filteredPools.length === 0 ? (
          <EmptyState
            title="No group pools found"
            description="Try clearing your filters to view sample collective selling pools."
          />
        ) : (
          <div className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3">
            {filteredPools.map((pool) => {
              const progressPct = Math.min(100, Math.round((pool.currentQuantity / pool.targetQuantity) * 100));
              return (
                <div key={pool.id} className="mm-card flex flex-col justify-between p-5">
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(pool.status)}`}
                      >
                        {formatStatusLabel(pool.status)}
                      </span>
                      <DemoDataBadge />
                    </div>

                    <h2 className="mt-3 text-base font-extrabold text-forest-900">{pool.title}</h2>
                    <p className="mt-1 text-xs font-semibold text-leaf-700">
                      {pool.cropName} ({pool.variety}) • Grade {pool.qualityGrade}
                    </p>

                    <div className="mt-4">
                      <div className="flex justify-between text-xs font-semibold text-slate-600">
                        <span>Pool Progress</span>
                        <span>
                          {pool.currentQuantity}/{pool.targetQuantity} {pool.unit} ({progressPct}%)
                        </span>
                      </div>
                      <div className="mt-1.5 h-2.5 w-full overflow-hidden rounded-full bg-forest-100">
                        <div className="h-full rounded-full bg-leaf" style={{ width: `${progressPct}%` }} />
                      </div>
                    </div>

                    <div className="mt-4 space-y-1.5 text-xs text-slate-600">
                      <p className="flex items-center gap-1.5">
                        <MapPin className="h-3.5 w-3.5 text-forest" />
                        {pool.district}, {pool.state} • {pool.targetMandi}
                      </p>
                      <p className="flex items-center gap-1.5">
                        <Users className="h-3.5 w-3.5 text-forest" />
                        {pool.memberCount} contributing farmers
                      </p>
                      <p className="flex items-center gap-1.5">
                        <Calendar className="h-3.5 w-3.5 text-forest" />
                        Deadline: {pool.deadline}
                      </p>
                    </div>
                  </div>

                  <div className="mt-5 flex items-center justify-between border-t border-slate-100 pt-4">
                    <div>
                      <p className="text-[11px] text-slate-500">Target Price (Demo)</p>
                      <p className="text-sm font-extrabold text-forest">
                        {formatINR(pool.targetPricePerUnit)}/{pool.unit}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setSelectedPool(pool)}
                      className="mm-btn-primary px-4 py-2 text-xs"
                    >
                      Inspect Pool
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <Modal
        isOpen={Boolean(selectedPool)}
        onClose={() => setSelectedPool(null)}
        title={selectedPool?.title ?? 'Group Pool'}
        subtitle="DEMO DATA — Joining & share calculation (/api/v1/pools/{id}/join) connects in Phase 6"
        footer={
          <button type="button" onClick={() => setSelectedPool(null)} className="mm-btn-secondary">
            Close
          </button>
        }
      >
        {selectedPool && (
          <div className="space-y-3 text-sm">
            <p className="text-slate-600">
              In Phase 6, farmers can join open pools by committing quantity from an active listing, with proportional share percentages automatically computed in PostgreSQL.
            </p>
            <div className="rounded-xl bg-offwhite p-4 text-xs space-y-1.5">
              <p>
                <strong>Crop:</strong> {selectedPool.cropName} ({selectedPool.variety})
              </p>
              <p>
                <strong>Target Mandi:</strong> {selectedPool.targetMandi}
              </p>
              <p>
                <strong>Committed Volume:</strong> {selectedPool.currentQuantity} / {selectedPool.targetQuantity} {selectedPool.unit}
              </p>
              <p>
                <strong>Target Collective Rate:</strong> {formatINR(selectedPool.targetPricePerUnit)} / {selectedPool.unit}
              </p>
            </div>
          </div>
        )}
      </Modal>
    </DashboardLayout>
  );
};
