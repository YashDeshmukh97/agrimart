import React, { useMemo, useState } from 'react';
import { MandiComparisonBarChart, MandiPriceTrendChart } from '../../components/charts/MandiPriceCharts';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { DataTable, TableColumn } from '../../components/ui/DataTable';
import { FilterPanel } from '../../components/ui/FilterPanel';
import { PageHeader } from '../../components/ui/PageHeader';
import { SearchBar } from '../../components/ui/SearchBar';
import { demoMandiComparison, demoMandiPriceTrend } from '../../data/demoData';
import { DemoMandiPricePoint } from '../../types';
import { formatINR } from '../../utils/formatters';

export const FarmerPricesPage: React.FC = () => {
  const [search, setSearch] = useState('');
  const [district, setDistrict] = useState('all');

  const filteredTrend = useMemo(() => {
    const q = search.trim().toLowerCase();
    return demoMandiPriceTrend.filter((row) => {
      const matchesSearch =
        !q ||
        row.mandiName.toLowerCase().includes(q) ||
        row.cropName.toLowerCase().includes(q) ||
        row.date.toLowerCase().includes(q);
      const matchesDistrict = district === 'all' || row.district === district;
      return matchesSearch && matchesDistrict;
    });
  }, [search, district]);

  const columns: TableColumn<DemoMandiPricePoint>[] = [
    { key: 'date', header: 'Date', render: (row) => <span className="font-semibold">{row.date}</span> },
    { key: 'mandi', header: 'Mandi', render: (row) => row.mandiName },
    { key: 'crop', header: 'Crop', render: (row) => row.cropName },
    { key: 'min', header: 'Min (Demo)', align: 'right', render: (row) => formatINR(row.minPrice) },
    {
      key: 'modal',
      header: 'Modal (Demo)',
      align: 'right',
      render: (row) => <span className="font-bold text-forest">{formatINR(row.modalPrice)}</span>,
    },
    { key: 'max', header: 'Max (Demo)', align: 'right', render: (row) => formatINR(row.maxPrice) },
  ];

  return (
    <DashboardLayout role="farmer">
      <PageHeader
        title="Mandi Price Intelligence"
        subtitle="Inspect sample min, modal, and max mandi price trends and compare regional APMCs."
        showDemoBadge
      />

      <div className="space-y-6">
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
          <MandiPriceTrendChart data={demoMandiPriceTrend} />
          <MandiComparisonBarChart data={demoMandiComparison} />
        </div>

        <SearchBar value={search} onChange={setSearch} placeholder="Filter sample mandi records by date or crop..." />

        <FilterPanel
          resultCount={filteredTrend.length}
          onReset={() => {
            setSearch('');
            setDistrict('all');
          }}
          fields={[
            {
              key: 'district',
              label: 'District',
              value: district,
              onChange: setDistrict,
              options: [
                { label: 'All Districts', value: 'all' },
                { label: 'Nashik', value: 'Nashik' },
              ],
            },
          ]}
        />

        <DataTable
          title="Sample Daily Mandi Price Records (INR / Quintal)"
          showDemoBadge
          columns={columns}
          data={filteredTrend}
          rowKey={(row) => `${row.mandiName}-${row.date}`}
        />
      </div>
    </DashboardLayout>
  );
};
