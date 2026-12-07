import React from 'react';
import { DemoDataBadge } from './DemoDataBadge';

interface StatCardProps {
  label: string;
  value: string | number;
  helperText?: string;
  icon: React.ReactNode;
  accent?: 'forest' | 'leaf' | 'gold';
  isDemo?: boolean;
}

export const StatCard: React.FC<StatCardProps> = ({
  label,
  value,
  helperText,
  icon,
  accent = 'forest',
  isDemo = true,
}) => {
  const iconBg =
    accent === 'gold'
      ? 'bg-gold-100 text-gold-700'
      : accent === 'leaf'
        ? 'bg-leaf-100 text-leaf-700'
        : 'bg-forest-50 text-forest';

  return (
    <div className="mm-card flex flex-col justify-between overflow-hidden p-5 transition hover:shadow-elevated">
      <div className="flex items-start justify-between gap-2.5">
        <div className="min-w-0 flex-1">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">{label}</p>
          <p className="mt-2 break-words text-xl font-extrabold text-forest-900 sm:text-2xl">{value}</p>
        </div>
        <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${iconBg}`}>
          {icon}
        </div>
      </div>
      {(helperText || isDemo) && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
          <span className="text-xs font-medium text-slate-600">{helperText ?? ''}</span>
          {isDemo && <DemoDataBadge />}
        </div>
      )}
    </div>
  );
};
