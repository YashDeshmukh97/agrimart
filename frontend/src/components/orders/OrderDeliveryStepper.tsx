import React from 'react';
import { Check, XCircle } from 'lucide-react';
import { useLanguage } from '../../context/LanguageContext';

interface StepTimestamps {
  acceptedAt?: string | null;
  paidAt?: string | null;
  assignedAt?: string | null;
  pickedUpAt?: string | null;
  deliveredAt?: string | null;
}

interface OrderDeliveryStepperProps {
  orderStatus?: string | null;
  paymentStatus?: string | null;
  deliveryStatus?: string | null;
  hasTransporter?: boolean;
  timestamps?: StepTimestamps;
  compact?: boolean;
}

const ASSIGNED_DELIVERY_STATUSES = new Set([
  'assigned',
  'pickup_scheduled',
  'ready_for_pickup',
  'picked_up',
  'in_transit',
  'delivery_attempted',
  'delivered',
  'completed',
]);

const PICKED_UP_DELIVERY_STATUSES = new Set([
  'picked_up',
  'in_transit',
  'delivery_attempted',
  'delivered',
  'completed',
]);

const DELIVERED_DELIVERY_STATUSES = new Set(['delivered', 'completed']);

function formatStepTime(iso?: string | null): string | null {
  if (!iso) return null;
  try {
    return new Date(iso).toLocaleDateString('en-IN', {
      day: '2-digit',
      month: 'short',
    });
  } catch {
    return null;
  }
}

export const OrderDeliveryStepper: React.FC<OrderDeliveryStepperProps> = ({
  orderStatus,
  paymentStatus,
  deliveryStatus,
  hasTransporter = false,
  timestamps,
  compact = false,
}) => {
  const { t } = useLanguage();

  if (orderStatus === 'cancelled' || deliveryStatus === 'cancelled') {
    return (
      <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-semibold text-red-700">
        <XCircle className="h-4 w-4 shrink-0" />
        <span>{t.stepper.cancelled}</span>
      </div>
    );
  }

  const paidDone =
    paymentStatus === 'paid' ||
    paymentStatus === 'refund_pending' ||
    paymentStatus === 'partially_refunded' ||
    paymentStatus === 'refunded';

  const deliveredDone =
    (deliveryStatus ? DELIVERED_DELIVERY_STATUSES.has(deliveryStatus) : false) ||
    orderStatus === 'delivered' ||
    orderStatus === 'completed';

  const pickedUpDone =
    deliveredDone ||
    (deliveryStatus ? PICKED_UP_DELIVERY_STATUSES.has(deliveryStatus) : false) ||
    orderStatus === 'dispatched';

  const assignedDone =
    pickedUpDone ||
    hasTransporter ||
    (deliveryStatus ? ASSIGNED_DELIVERY_STATUSES.has(deliveryStatus) : false);

  const acceptedDone = true;

  const steps = [
    { key: 'accepted', label: t.stepper.bidAccepted, done: acceptedDone, time: timestamps?.acceptedAt },
    { key: 'paid', label: t.stepper.paid, done: paidDone, time: timestamps?.paidAt },
    { key: 'assigned', label: t.stepper.transporterAssigned, done: assignedDone, time: timestamps?.assignedAt },
    { key: 'picked_up', label: t.stepper.pickedUp, done: pickedUpDone, time: timestamps?.pickedUpAt },
    { key: 'delivered', label: t.stepper.delivered, done: deliveredDone, time: timestamps?.deliveredAt },
  ];

  const firstIncompleteIdx = steps.findIndex((s) => !s.done);

  return (
    <div className="w-full overflow-x-auto py-1">
      <div className={`flex items-start justify-between gap-1 ${compact ? 'min-w-[300px]' : 'min-w-[440px]'}`}>
        {steps.map((step, idx) => {
          const isCurrent = idx === firstIncompleteIdx;
          const timeStr = step.done ? formatStepTime(step.time) : null;
          return (
            <React.Fragment key={step.key}>
              <div className="flex flex-1 flex-col items-center text-center">
                <div
                  className={`flex items-center justify-center rounded-full border font-bold transition ${
                    compact ? 'h-5 w-5 text-[10px]' : 'h-7 w-7 text-xs'
                  } ${
                    step.done
                      ? 'border-forest bg-forest text-white'
                      : isCurrent
                        ? 'border-gold-500 bg-gold-50 text-gold-900 ring-2 ring-gold-200'
                        : 'border-slate-200 bg-white text-slate-400'
                  }`}
                >
                  {step.done ? <Check className={compact ? 'h-3 w-3' : 'h-3.5 w-3.5'} /> : idx + 1}
                </div>
                <span
                  className={`mt-1 leading-tight ${
                    compact ? 'text-[9px]' : 'text-[11px]'
                  } ${
                    step.done
                      ? 'font-bold text-forest-900'
                      : isCurrent
                        ? 'font-bold text-gold-900'
                        : 'font-medium text-slate-400'
                  }`}
                >
                  {step.label}
                </span>
                {!compact && timeStr && (
                  <span className="mt-0.5 text-[10px] text-slate-500">{timeStr}</span>
                )}
              </div>
              {idx < steps.length - 1 && (
                <div
                  className={`${compact ? 'mt-2.5' : 'mt-3.5'} h-0.5 flex-1 rounded-full ${
                    steps[idx + 1].done ? 'bg-forest' : 'bg-slate-200'
                  }`}
                />
              )}
            </React.Fragment>
          );
        })}
      </div>
    </div>
  );
};
