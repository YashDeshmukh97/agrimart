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
import { MandiComparisonItem, MandiTrendPoint } from '../../api/mandis';
import { useLanguage } from '../../context/LanguageContext';
import { formatNumber } from '../../utils/formatters';
import { FreshnessBadge } from '../ui/FreshnessBadge';

interface PriceTrendChartProps {
  data: MandiTrendPoint[];
  title?: string;
  subtitle?: string;
}

export const MandiPriceTrendChart: React.FC<PriceTrendChartProps> = ({
  data,
  title,
  subtitle,
}) => {
  const { t, language } = useLanguage();
  const latest = data[data.length - 1];
  const chartData = data.map((row) => ({
    date: row.recorded_date,
    minPrice: Number(row.min_price),
    modalPrice: Number(row.modal_price),
    maxPrice: Number(row.max_price),
    unit: row.unit,
  }));

  return (
    <div className="mm-card mm-animate-fade-up min-w-0 p-5">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-base font-bold text-forest-900">
            {title ??
              (latest
                ? `${latest.crop_name} (${latest.mandi_name})`
                : t.mandi.trendTitle)}
          </h3>
          <p className="text-xs text-slate-500">
            {subtitle ??
              (latest
                ? `${t.mandi.sourceLabel}: ${latest.source} • ₹ / ${latest.unit}`
                : t.mandi.emptyChartsNote)}
          </p>
        </div>
        {latest ? (
          <FreshnessBadge status={latest.freshness_status} />
        ) : (
          <FreshnessBadge status="UNAVAILABLE" />
        )}
      </div>

      {chartData.length === 0 ? (
        <div className="flex h-64 items-center justify-center rounded-xl border border-dashed border-forest-200 bg-offwhite/70 px-4 text-center text-xs text-slate-500">
          {t.mandi.emptyChartsNote}
        </div>
      ) : (
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id="modalFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#4F9D69" stopOpacity={0.35} />
                  <stop offset="95%" stopColor="#4F9D69" stopOpacity={0.04} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E7D5" />
              <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#475569' }} />
              <YAxis tick={{ fontSize: 12, fill: '#475569' }} domain={['auto', 'auto']} />
              <Tooltip
                formatter={(value: number) => [`₹${formatNumber(value, language)}`, '']}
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
                name={t.mandi.maxPriceLabel}
                stroke="#E5B94B"
                fill="none"
                strokeWidth={2}
              />
              <Area
                type="monotone"
                dataKey="modalPrice"
                name={t.mandi.modalPriceLabel}
                stroke="#174D35"
                fill="url(#modalFill)"
                strokeWidth={2.5}
              />
              <Area
                type="monotone"
                dataKey="minPrice"
                name={t.mandi.minPriceLabel}
                stroke="#4F9D69"
                fill="none"
                strokeDasharray="4 4"
                strokeWidth={1.8}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
};

interface MandiComparisonBarChartProps {
  data: MandiComparisonItem[];
  title?: string;
  subtitle?: string;
}

export const MandiComparisonBarChart: React.FC<MandiComparisonBarChartProps> = ({
  data,
  title,
  subtitle,
}) => {
  const { t, language } = useLanguage();
  const first = data[0];
  const chartData = data.map((row) => ({
    mandi: row.mandi_name,
    modalPrice: Number(row.modal_price),
  }));

  return (
    <div className="mm-card mm-animate-fade-up min-w-0 p-5">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-base font-bold text-forest-900">
            {title ?? t.mandi.comparisonTitle}
          </h3>
          <p className="text-xs text-slate-500">
            {subtitle ??
              (first
                ? `${first.crop_name} • ${t.mandi.recordedLabel}: ${first.recorded_date}`
                : t.mandi.emptyChartsNote)}
          </p>
        </div>
        {first ? (
          <FreshnessBadge status={first.freshness_status} ageDays={first.age_days} />
        ) : (
          <FreshnessBadge status="UNAVAILABLE" />
        )}
      </div>

      {chartData.length === 0 ? (
        <div className="flex h-64 items-center justify-center rounded-xl border border-dashed border-forest-200 bg-offwhite/70 px-4 text-center text-xs text-slate-500">
          {t.mandi.emptyChartsNote}
        </div>
      ) : (
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E7D5" />
              <XAxis dataKey="mandi" tick={{ fontSize: 11, fill: '#475569' }} />
              <YAxis tick={{ fontSize: 12, fill: '#475569' }} />
              <Tooltip
                formatter={(value: number) => [`₹${formatNumber(value, language)}`, t.mandi.modalPriceLabel]}
                contentStyle={{
                  borderRadius: '12px',
                  borderColor: '#D2E7DC',
                  fontSize: '12px',
                }}
              />
              <Bar
                dataKey="modalPrice"
                name={t.mandi.modalPriceLabel}
                fill="#174D35"
                radius={[8, 8, 0, 0]}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
};
