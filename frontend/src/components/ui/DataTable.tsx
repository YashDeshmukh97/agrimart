import React from 'react';
import { EmptyState } from './EmptyState';
import { LoadingSpinner } from './LoadingSpinner';
import { DemoDataBadge } from './DemoDataBadge';

export interface TableColumn<T> {
  key: string;
  header: string;
  render: (row: T) => React.ReactNode;
  align?: 'left' | 'right' | 'center';
}

interface DataTableProps<T> {
  columns: TableColumn<T>[];
  data: T[];
  rowKey: (row: T) => string;
  isLoading?: boolean;
  emptyTitle?: string;
  emptyDescription?: string;
  title?: string;
  showDemoBadge?: boolean;
  mobileScrollHint?: string;
}

export function DataTable<T>({
  columns,
  data,
  rowKey,
  isLoading = false,
  emptyTitle = 'No records available',
  emptyDescription = 'There are no items matching your current criteria.',
  title,
  showDemoBadge = false,
  mobileScrollHint,
}: DataTableProps<T>) {
  if (isLoading) {
    return <LoadingSpinner />;
  }

  if (data.length === 0) {
    return <EmptyState title={emptyTitle} description={emptyDescription} />;
  }

  return (
    <div className="mm-card max-w-full overflow-hidden">
      {(title || showDemoBadge) && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-forest-100 bg-offwhite-50 px-4 py-3 sm:px-5 sm:py-3.5">
          {title && <h2 className="text-base font-bold text-forest-900">{title}</h2>}
          {showDemoBadge && <DemoDataBadge />}
        </div>
      )}
      {mobileScrollHint && (
        <div className="flex items-center justify-between border-b border-forest-100 bg-forest-50/40 px-4 py-1.5 text-[11px] font-semibold text-forest-700 sm:hidden">
          <span>← {mobileScrollHint} →</span>
        </div>
      )}
      <div className="w-full overflow-x-auto [-webkit-overflow-scrolling:touch]">
        <table className="min-w-full divide-y divide-forest-100 text-left text-xs sm:text-sm">
          <thead className="bg-forest-50/70">
            <tr>
              {columns.map((col) => (
                <th
                  key={col.key}
                  scope="col"
                  className={`whitespace-nowrap px-3 py-2.5 text-[11px] font-bold uppercase tracking-wider text-forest-800 sm:px-4 sm:py-3.5 sm:text-xs ${
                    col.align === 'right'
                      ? 'text-right'
                      : col.align === 'center'
                        ? 'text-center'
                        : 'text-left'
                  }`}
                >
                  {col.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 bg-white">
            {data.map((row) => (
              <tr key={rowKey(row)} className="transition hover:bg-offwhite/70">
                {columns.map((col) => (
                  <td
                    key={col.key}
                    className={`whitespace-nowrap px-3 py-2.5 text-slate-700 sm:px-4 sm:py-3.5 ${
                      col.align === 'right'
                        ? 'text-right'
                        : col.align === 'center'
                          ? 'text-center'
                          : 'text-left'
                    }`}
                  >
                    {col.render(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
