import React from 'react';
import { FreshnessStatus } from '../../api/mandis';
import { useLanguage } from '../../context/LanguageContext';
import { DemoDataBadge } from './DemoDataBadge';

interface FreshnessBadgeProps {
  status: FreshnessStatus;
  ageDays?: number | null;
}

export const FreshnessBadge: React.FC<FreshnessBadgeProps> = ({ status, ageDays }) => {
  const { t } = useLanguage();

  if (status === 'DEMO') {
    return <DemoDataBadge />;
  }

  const labelMap: Record<Exclude<FreshnessStatus, 'DEMO'>, string> = {
    FRESH: t.mandi.freshnessFresh,
    RECENT: t.mandi.freshnessRecent,
    STALE: t.mandi.freshnessStale,
    UNAVAILABLE: t.mandi.freshnessUnavailable,
  };

  const styleMap: Record<Exclude<FreshnessStatus, 'DEMO'>, string> = {
    FRESH: 'border-emerald-200 bg-emerald-50 text-emerald-800',
    RECENT: 'border-leaf-200 bg-leaf-50 text-forest-800',
    STALE: 'border-amber-300 bg-amber-50 text-amber-900',
    UNAVAILABLE: 'border-slate-200 bg-slate-100 text-slate-600',
  };

  const ageSuffix =
    typeof ageDays === 'number' && ageDays >= 0 ? ` (${ageDays}${t.shared.daysShort})` : '';

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${styleMap[status]}`}
    >
      {labelMap[status]}
      {ageSuffix}
    </span>
  );
};
