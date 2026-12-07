import React from 'react';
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
import { DemoMandiComparison, DemoMandiPricePoint } from '../../types';
import { DemoDataBadge } from '../ui/DemoDataBadge';

interface PriceTrendChartProps {
  data: DemoMandiPricePoint[];
  title?: string;
  subtitle?: string;
}

export const MandiPriceTrendChart: React.FC<PriceTrendChartProps> = ({
  data,
  title = '7-Day Onion Modal Price Trend (Lasalgaon APMC)',
  subtitle = 'Sample INR / Quintal price band for Phase 1 chart preview',
}) => {
  return (
    <div className="mm-card p-5">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-base font-bold text-forest-900">{title}</h3>
          <p className="text-xs text-slate-500">{subtitle}</p>
        </div>
        <DemoDataBadge />
      </div>
      <div className="h-72 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
            <defs>
              <linearGradient id="modalFill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#4F9D69" stopOpacity={0.35} />
                <stop offset="95%" stopColor="#4F9D69" stopOpacity={0.04} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="#E2E7D5" />
            <XAxis dataKey="date" tick={{ fontSize: 12, fill: '#475569' }} />
            <YAxis tick={{ fontSize: 12, fill: '#475569' }} domain={['dataMin - 150', 'dataMax + 150']} />
            <Tooltip
              formatter={(value: number) => [`₹${value.toLocaleString('en-IN')} / qtl`, '']}
              contentStyle={{
                borderRadius: '12px',
                borderColor: '#D2E7DC',
                fontSize: '12px',
              }}
            />
            <Legend wrapperStyle={{ fontSize: '12px' }} />
            <Area
              type="monotone"
              dataKey="maxPrice"
              name="Max Price (Demo)"
              stroke="#E5B94B"
              fill="none"
              strokeWidth={2}
            />
            <Area
              type="monotone"
              dataKey="modalPrice"
              name="Modal Price (Demo)"
              stroke="#174D35"
              fill="url(#modalFill)"
              strokeWidth={2.5}
            />
            <Area
              type="monotone"
              dataKey="minPrice"
              name="Min Price (Demo)"
              stroke="#4F9D69"
              fill="none"
              strokeDasharray="4 4"
              strokeWidth={1.8}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};

interface MandiComparisonBarChartProps {
  data: DemoMandiComparison[];
  title?: string;
  subtitle?: string;
}

export const MandiComparisonBarChart: React.FC<MandiComparisonBarChartProps> = ({
  data,
  title = 'Cross-Mandi Modal Price Comparison',
  subtitle = 'Sample INR / Quintal across regional APMCs',
}) => {
  return (
    <div className="mm-card p-5">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-base font-bold text-forest-900">{title}</h3>
          <p className="text-xs text-slate-500">{subtitle}</p>
        </div>
        <DemoDataBadge />
      </div>
      <div className="h-72 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#E2E7D5" />
            <XAxis dataKey="mandi" tick={{ fontSize: 11, fill: '#475569' }} />
            <YAxis tick={{ fontSize: 12, fill: '#475569' }} />
            <Tooltip
              formatter={(value: number) => [`₹${value.toLocaleString('en-IN')} / qtl`, 'Modal Price (Demo)']}
              contentStyle={{
                borderRadius: '12px',
                borderColor: '#D2E7DC',
                fontSize: '12px',
              }}
            />
            <Bar dataKey="modalPrice" name="Modal Price (Demo)" fill="#174D35" radius={[8, 8, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};
