import React from 'react';
import { DemoDataBadge } from './DemoDataBadge';

interface PageHeaderProps {
  title: string;
  subtitle?: string;
  showDemoBadge?: boolean;
  actions?: React.ReactNode;
}

export const PageHeader: React.FC<PageHeaderProps> = ({
  title,
  subtitle,
  showDemoBadge = false,
  actions,
}) => {
  return (
    <div className="mb-6 flex flex-col gap-4 border-b border-forest-100 pb-5 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="text-2xl font-extrabold tracking-tight text-forest-900 sm:text-3xl">{title}</h1>
          {showDemoBadge && <DemoDataBadge />}
        </div>
        {subtitle && <p className="mt-1.5 text-sm text-slate-600">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2.5">{actions}</div>}
    </div>
  );
};
