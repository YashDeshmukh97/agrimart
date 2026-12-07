import React from 'react';
import { RotateCcw, SlidersHorizontal } from 'lucide-react';
import { useLanguage } from '../../context/LanguageContext';

export interface FilterOption {
  label: string;
  value: string;
}

export interface FilterField {
  key: string;
  label: string;
  value: string;
  options: FilterOption[];
  onChange: (value: string) => void;
}

interface FilterPanelProps {
  fields: FilterField[];
  onReset: () => void;
  resultCount?: number;
}

export const FilterPanel: React.FC<FilterPanelProps> = ({ fields, onReset, resultCount }) => {
  const { t } = useLanguage();

  return (
    <div className="mm-card p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-bold text-forest-900">
          <SlidersHorizontal className="h-4 w-4 text-leaf-600" />
          <span>{t.common.filters}</span>
          {typeof resultCount === 'number' && (
            <span className="rounded-full bg-forest-50 px-2.5 py-0.5 text-xs font-semibold text-forest">
              {resultCount}
            </span>
          )}
        </div>
        <button
          type="button"
          onClick={onReset}
          className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-semibold text-forest hover:bg-forest-50"
        >
          <RotateCcw className="h-3.5 w-3.5" />
          <span>{t.common.reset}</span>
        </button>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {fields.map((field) => (
          <div key={field.key}>
            <label htmlFor={`filter-${field.key}`} className="mb-1 block text-xs font-semibold text-slate-600">
              {field.label}
            </label>
            <select
              id={`filter-${field.key}`}
              value={field.value}
              onChange={(e) => field.onChange(e.target.value)}
              className="mm-input"
            >
              {field.options.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
        ))}
      </div>
    </div>
  );
};
