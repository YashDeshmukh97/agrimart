import React from 'react';
import { FlaskConical } from 'lucide-react';
import { useLanguage } from '../../context/LanguageContext';

interface DemoDataBadgeProps {
  label?: string;
  className?: string;
}

export const DemoDataBadge: React.FC<DemoDataBadgeProps> = ({ label, className = '' }) => {
  const { t } = useLanguage();
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border border-gold-400/70 bg-gold-100 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wide text-gold-700 ${className}`}
      title="Sample demonstration data — not live production records"
    >
      <FlaskConical className="h-3 w-3 shrink-0" />
      <span>{label ?? t.common.demoData}</span>
    </span>
  );
};
