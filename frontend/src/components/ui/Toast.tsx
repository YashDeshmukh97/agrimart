import React from 'react';
import { AlertCircle, CheckCircle2, Info, TriangleAlert, X } from 'lucide-react';
import { useToast } from '../../context/ToastContext';
import { useLanguage } from '../../context/LanguageContext';
import { ToastMessage } from '../../types';

const iconMap: Record<ToastMessage['type'], React.ReactNode> = {
  success: <CheckCircle2 className="h-5 w-5 text-leaf-600" />,
  error: <AlertCircle className="h-5 w-5 text-red-600" />,
  warning: <TriangleAlert className="h-5 w-5 text-gold-600" />,
  info: <Info className="h-5 w-5 text-forest" />,
};

const styleMap: Record<ToastMessage['type'], string> = {
  success: 'border-leaf-200 bg-white',
  error: 'border-red-200 bg-red-50/90',
  warning: 'border-gold-300 bg-gold-50/95',
  info: 'border-forest-200 bg-white',
};

export const ToastContainer: React.FC = () => {
  const { toasts, dismissToast } = useToast();
  const { t } = useLanguage();

  if (toasts.length === 0) return null;

  return (
    <div
      className="fixed bottom-4 right-4 z-[60] flex w-[calc(100%-2rem)] max-w-sm flex-col gap-2.5 sm:bottom-6 sm:right-6"
      aria-live="polite"
    >
      {toasts.map((toast) => (
        <div
          key={toast.id}
          role="alert"
          onClick={() => {
            if (toast.onClick) {
              toast.onClick();
              dismissToast(toast.id);
            }
          }}
          className={`flex items-start gap-3 rounded-2xl border p-4 shadow-elevated transition ${styleMap[toast.type]} ${
            toast.onClick ? 'cursor-pointer hover:border-forest-300' : ''
          }`}
        >
          <div className="mt-0.5 shrink-0">{iconMap[toast.type]}</div>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-bold text-slate-900">{toast.title}</p>
            {toast.description && <p className="mt-1 text-xs text-slate-600">{toast.description}</p>}
          </div>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              dismissToast(toast.id);
            }}
            aria-label={t.shared.dismissNotification}
            className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      ))}
    </div>
  );
};
