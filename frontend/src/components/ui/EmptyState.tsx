import React from 'react';
import { Inbox } from 'lucide-react';

interface EmptyStateProps {
  title: string;
  description: string;
  icon?: React.ReactNode;
  action?: React.ReactNode;
}

export const EmptyState: React.FC<EmptyStateProps> = ({ title, description, icon, action }) => {
  return (
    <div className="mm-card mm-animate-fade-up flex flex-col items-center justify-center border-dashed border-forest-200 bg-gradient-to-b from-white to-offwhite/70 px-6 py-12 text-center">
      <div className="relative mb-4 flex h-14 w-14 items-center justify-center rounded-2xl border border-forest-100 bg-forest-50 text-forest shadow-sm">
        {icon ?? <Inbox className="h-7 w-7" />}
        <span
          aria-hidden="true"
          className="absolute -right-1 -top-1 h-3 w-3 rounded-full border-2 border-white bg-gold"
        />
      </div>
      <h3 className="text-base font-bold text-slate-900">{title}</h3>
      <p className="mt-1.5 max-w-md text-sm leading-relaxed text-slate-600">{description}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
};
