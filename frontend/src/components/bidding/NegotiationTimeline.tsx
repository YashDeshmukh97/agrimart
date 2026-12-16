import React from 'react';
import {
  CheckCircle2,
  Clock,
  MessageSquare,
  Repeat,
  Send,
  XCircle,
} from 'lucide-react';
import { BidNegotiationEvent } from '../../api/bids';
import { useLanguage } from '../../context/LanguageContext';
import { CropUnit } from '../../types';
import { formatDate, formatINR } from '../../utils/formatters';

interface NegotiationTimelineProps {
  events: BidNegotiationEvent[];
  unit: CropUnit;
}

export const NegotiationTimeline: React.FC<NegotiationTimelineProps> = ({
  events,
  unit,
}) => {
  const { t, language } = useLanguage();

  const getActionMeta = (event: BidNegotiationEvent) => {
    switch (event.action) {
      case 'offer':
        return {
          label: t.bidding.actionOffer,
          badgeClass: 'border-forest-200 bg-forest-50 text-forest-800',
          Icon: Send,
        };
      case 'counter':
        return {
          label:
            event.actor_role === 'farmer'
              ? t.bidding.actionCounterFarmer
              : t.bidding.actionCounterBuyer,
          badgeClass: 'border-gold-300 bg-gold-50 text-gold-800',
          Icon: Repeat,
        };
      case 'accept':
        return {
          label: t.bidding.actionAccept,
          badgeClass: 'border-leaf-300 bg-leaf-100 text-forest-900',
          Icon: CheckCircle2,
        };
      case 'reject':
        return {
          label: t.bidding.actionReject,
          badgeClass: 'border-red-200 bg-red-50 text-red-700',
          Icon: XCircle,
        };
      case 'withdraw':
        return {
          label: t.bidding.actionWithdraw,
          badgeClass: 'border-slate-200 bg-slate-100 text-slate-700',
          Icon: XCircle,
        };
    }
  };

  return (
    <div className="mm-card p-6">
      <div className="mb-4">
        <h2 className="text-base font-bold text-forest-900">{t.bidding.historyTitle}</h2>
        <p className="text-xs text-slate-500">{t.bidding.historySubtitle}</p>
      </div>

      {events.length === 0 ? (
        <p className="text-xs text-slate-500">{t.common.noResults}</p>
      ) : (
        <ol className="relative space-y-4 border-l-2 border-forest-100 pl-5">
          {events.map((event) => {
            const { label, badgeClass, Icon } = getActionMeta(event);
            const roleLabel =
              event.actor_role === 'buyer' ? 'Buyer' : 'Farmer';

            return (
              <li key={event.id} className="relative rounded-2xl border border-forest-100 bg-offwhite p-4">
                <span
                  aria-hidden="true"
                  className="absolute -left-[29px] top-4 flex h-5 w-5 items-center justify-center rounded-full border-2 border-white bg-forest text-white shadow-sm"
                >
                  <Icon className="h-3 w-3" />
                </span>

                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-md bg-forest-900 px-2 py-0.5 text-[11px] font-bold uppercase text-white">
                      {roleLabel}
                    </span>
                    <span className="text-sm font-bold text-forest-900">
                      {event.actor_name}
                    </span>
                    <span
                      className={`inline-flex rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${badgeClass}`}
                    >
                      {label}
                    </span>
                  </div>

                  <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
                    <Clock className="h-3 w-3" />
                    {formatDate(event.created_at, language, { dateStyle: 'medium', timeStyle: 'short' })}
                  </span>
                </div>

                <div className="mt-2 flex flex-wrap items-baseline gap-3 text-sm">
                  <span className="font-extrabold text-forest">
                    {formatINR(Number(event.proposed_price_per_unit))}/{unit}
                  </span>
                  <span className="text-xs font-semibold text-slate-600">
                    • {Number(event.proposed_quantity)} {unit}
                  </span>
                </div>

                {event.note && (
                  <p className="mt-2 flex items-start gap-1.5 rounded-xl bg-white px-3 py-2 text-xs text-slate-700">
                    <MessageSquare className="mt-0.5 h-3.5 w-3.5 shrink-0 text-leaf-600" />
                    <span>{event.note}</span>
                  </p>
                )}
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
};
