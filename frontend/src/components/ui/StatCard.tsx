import React from 'react';
import { AnimatedNumber } from './AnimatedNumber';
import { DemoDataBadge } from './DemoDataBadge';

interface StatCardProps {
  label: string;
  value: string | number;
  animatedNumber?: number;
  formatValue?: (val: number) => string;
  helperText?: string;
  icon: React.ReactNode;
  accent?: 'forest' | 'leaf' | 'gold';
  isDemo?: boolean;
}

export const StatCard: React.FC<StatCardProps> = ({
  label,
  value,
  animatedNumber,
  formatValue,
  helperText,
  icon,
  accent = 'forest',
  isDemo = false,
}) => {
  const iconBg =
    accent === 'gold'
      ? 'bg-gold-100 text-gold-700'
      : accent === 'leaf'
        ? 'bg-leaf-100 text-leaf-700'
        : 'bg-forest-50 text-forest';

  const numericTarget =
    typeof animatedNumber === 'number'
      ? animatedNumber
      : typeof value === 'number'
        ? value
        : null;

  return (
    <div className="mm-card-interactive mm-animate-fade-up flex flex-col justify-between overflow-hidden p-5">
      <div className="flex items-start justify-between gap-2.5">
        <div className="min-w-0 flex-1">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">{label}</p>
          <p className="mt-2 break-words text-xl font-extrabold text-forest-900 sm:text-2xl">
            {numericTarget !== null ? (
              <AnimatedNumber value={numericTarget} formatter={formatValue} />
            ) : (
              value
            )}
          </p>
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
