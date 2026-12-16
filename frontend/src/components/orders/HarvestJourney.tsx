import React from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  Package,
  ShieldCheck,
  Sprout,
  Truck,
  XCircle,
} from 'lucide-react';
import { DeliverySummary } from '../../api/logistics';
import { OrderStatus } from '../../api/orders';
import { useLanguage } from '../../context/LanguageContext';
import { formatDate, formatStatusLabel } from '../../utils/formatters';

interface HarvestJourneyProps {
  orderStatus: OrderStatus;
  delivery?: DeliverySummary | null;
  confirmedAt?: string | null;
  completedAt?: string | null;
  cancelledAt?: string | null;
  cancellationReason?: string | null;
  compact?: boolean;
}

type CanonicalStage =
  | 'placed'
  | 'confirmed'
  | 'processing'
  | 'ready_for_pickup'
  | 'dispatched'
  | 'delivered'
  | 'completed';

const STAGE_ORDER: CanonicalStage[] = [
  'placed',
  'confirmed',
  'processing',
  'ready_for_pickup',
  'dispatched',
  'delivered',
  'completed',
];

function normalizeOrderStage(status: OrderStatus): CanonicalStage | 'cancelled' | 'disputed' {
  switch (status) {
    case 'pending_confirmation':
    case 'placed':
      return 'placed';
    case 'confirmed':
      return 'confirmed';
    case 'packed':
    case 'processing':
      return 'processing';
    case 'ready_for_pickup':
      return 'ready_for_pickup';
    case 'in_transit':
    case 'dispatched':
      return 'dispatched';
    case 'delivered':
      return 'delivered';
    case 'completed':
      return 'completed';
    case 'cancelled':
      return 'cancelled';
    case 'disputed':
      return 'disputed';
  }
}

export const HarvestJourney: React.FC<HarvestJourneyProps> = ({
  orderStatus,
  delivery,
  confirmedAt,
  completedAt,
  cancelledAt,
  cancellationReason,
  compact = false,
}) => {
  const { t, language } = useLanguage();
  const normalized = normalizeOrderStage(orderStatus);
  const isCancelled = normalized === 'cancelled';
  const isDisputed = normalized === 'disputed';
  const hasDeliveryIssue =
    delivery?.status === 'failed' || delivery?.status === 'delivery_attempted';

  // When cancelled, show only confirmed progress if farmer had confirmed prior to cancellation.
  const currentIndex = isCancelled
    ? confirmedAt
      ? 1
      : 0
    : isDisputed
      ? 4
      : STAGE_ORDER.indexOf(normalized);

  const stageMeta: Record<
    CanonicalStage,
    { label: string; icon: React.ReactNode }
  > = {
    placed: {
      label: t.phaseC.journeyPlaced,
      icon: <ClipboardCheck className="h-4 w-4" />,
    },
    confirmed: {
      label: t.phaseC.journeyConfirmed,
      icon: <CheckCircle2 className="h-4 w-4" />,
    },
    processing: {
      label: t.phaseC.journeyProcessing,
      icon: <Sprout className="h-4 w-4" />,
    },
    ready_for_pickup: {
      label: t.phaseC.journeyReady,
      icon: <Package className="h-4 w-4" />,
    },
    dispatched: {
      label: t.phaseC.journeyDispatched,
      icon: <Truck className="h-4 w-4" />,
    },
    delivered: {
      label: t.phaseC.journeyDelivered,
      icon: <CheckCircle2 className="h-4 w-4" />,
    },
    completed: {
      label: t.phaseC.journeyCompleted,
      icon: <ShieldCheck className="h-4 w-4" />,
    },
  };

  const progressPercent = isCancelled
    ? 0
    : Math.round((currentIndex / (STAGE_ORDER.length - 1)) * 100);

  if (compact) {
    return (
      <div className="space-y-2">
        <div className="flex items-center justify-between text-[11px] font-semibold text-slate-600">
          <span>
            {isCancelled
              ? t.phaseC.journeyCancelledTitle
              : isDisputed
                ? t.phaseC.journeyDisputedTitle
                : stageMeta[STAGE_ORDER[Math.max(0, currentIndex)]].label}
          </span>
          <span>{isCancelled ? '—' : `${progressPercent}%`}</span>
        </div>
        <div className="h-2 w-full overflow-hidden rounded-full bg-forest-50">
          <div
            className={`h-full rounded-full transition-all duration-500 ${
              isCancelled
                ? 'w-full bg-red-400'
                : hasDeliveryIssue || isDisputed
                  ? 'bg-gold-500'
                  : 'bg-gradient-to-r from-forest to-leaf'
            }`}
            style={isCancelled ? undefined : { width: `${Math.max(12, progressPercent)}%` }}
          />
        </div>
      </div>
    );
  }

  return (
    <section
      aria-label={t.phaseC.harvestJourneyTitle}
      className="mm-card mm-animate-fade-up p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-extrabold text-forest-900">
            {t.phaseC.harvestJourneyTitle}
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            {t.phaseC.harvestJourneySubtitle}
          </p>
        </div>
        {delivery && (
          <div className="inline-flex items-center gap-1.5 rounded-full border border-forest-100 bg-offwhite px-3 py-1 text-xs font-semibold text-forest-900">
            <Truck className="h-3.5 w-3.5 text-forest" />
            <span>
              {t.phaseC.deliverySyncLabel}: {delivery.delivery_reference} ({formatStatusLabel(delivery.status)})
            </span>
          </div>
        )}
      </div>

      {/* Special state alerts (real order cancellation, dispute, or failed delivery attempt) */}
      {isCancelled && (
        <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-800">
          <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
          <div>
            <p className="font-bold">{t.phaseC.journeyCancelledTitle}</p>
            {cancellationReason && <p className="mt-0.5">{cancellationReason}</p>}
            {cancelledAt && (
              <p className="mt-0.5 text-[11px] text-red-700/90">
                {formatDate(cancelledAt, language, { dateStyle: 'medium', timeStyle: 'short' })}
              </p>
            )}
          </div>
        </div>
      )}

      {isDisputed && (
        <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-900">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <p className="font-bold">{t.phaseC.journeyDisputedTitle}</p>
        </div>
      )}

      {hasDeliveryIssue && delivery && (
        <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-800">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
          <div>
            <p className="font-bold">
              {t.phaseC.journeyFailedDeliveryTitle} ({formatStatusLabel(delivery.status)})
            </p>
            {delivery.failure_reason && <p className="mt-0.5">{delivery.failure_reason}</p>}
          </div>
        </div>
      )}

      {/* Horizontal stepper on tablet/desktop, clean vertical track on mobile */}
      <ol className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-7 sm:gap-2">
        {STAGE_ORDER.map((stage, idx) => {
          const isCompleted = !isCancelled && idx < currentIndex;
          const isCurrent = !isCancelled && idx === currentIndex;
          const isReachedBeforeCancel = isCancelled && idx <= currentIndex;

          const circleClass = isCancelled
            ? isReachedBeforeCancel
              ? 'border-red-300 bg-red-50 text-red-600'
              : 'border-slate-200 bg-slate-50 text-slate-400'
            : isCompleted
              ? 'border-forest bg-forest text-white shadow-sm'
              : isCurrent
                ? hasDeliveryIssue && stage === 'dispatched'
                  ? 'border-red-500 bg-red-50 text-red-700 ring-4 ring-red-100'
                  : 'border-gold-500 bg-gold-100 text-forest-900 ring-4 ring-gold-100/70'
                : 'border-slate-200 bg-offwhite text-slate-400';

          const connectorActive = !isCancelled && idx < currentIndex;

          return (
            <li
              key={stage}
              aria-current={isCurrent ? 'step' : undefined}
              className="relative flex items-center gap-3 sm:flex-col sm:items-center sm:text-center"
            >
              {/* Desktop horizontal connector */}
              {idx < STAGE_ORDER.length - 1 && (
                <div
                  aria-hidden="true"
                  className={`hidden sm:block absolute left-1/2 top-4 h-0.5 w-full -z-0 transition-colors duration-300 ${
                    connectorActive ? 'bg-leaf-500' : 'bg-slate-200'
                  }`}
                />
              )}

              <div
                className={`relative z-10 flex h-8 w-8 shrink-0 items-center justify-center rounded-full border-2 transition-all duration-300 ${circleClass}`}
              >
                {stageMeta[stage].icon}
              </div>

              <div className="min-w-0">
                <p
                  className={`text-xs leading-tight ${
                    isCurrent
                      ? 'font-extrabold text-forest-900'
                      : isCompleted
                        ? 'font-bold text-forest'
                        : 'font-medium text-slate-500'
                  }`}
                >
                  {stageMeta[stage].label}
                </p>
                {stage === 'confirmed' && confirmedAt && (
                  <p className="mt-0.5 text-[10px] text-slate-400">
                    {formatDate(confirmedAt, language)}
                  </p>
                )}
                {stage === 'completed' && completedAt && (
                  <p className="mt-0.5 text-[10px] text-emerald-700">
                    {formatDate(completedAt, language)}
                  </p>
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
};
