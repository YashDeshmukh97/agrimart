import React from 'react';
import { CheckCircle2, Printer, ShieldCheck } from 'lucide-react';
import { OrderDetail } from '../../api/orders';
import { PaymentSummary } from '../../api/payments';
import { useLanguage } from '../../context/LanguageContext';
import { formatDate, formatINR } from '../../utils/formatters';
import { Modal } from '../ui/Modal';

interface PaymentReceiptModalProps {
  isOpen: boolean;
  onClose: () => void;
  order: OrderDetail;
  payment: PaymentSummary;
}

export const PaymentReceiptModal: React.FC<PaymentReceiptModalProps> = ({
  isOpen,
  onClose,
  order,
  payment,
}) => {
  const { t, language } = useLanguage();
  const txRef = payment.gateway_payment_id || payment.payment_reference;
  const paidTimestamp = payment.captured_at || payment.verified_at || order.created_at;

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title={t.receipt.modalTitle}
      subtitle={t.receipt.modalSubtitle}
      maxWidthClass="max-w-xl"
      footer={
        <div className="no-print flex w-full items-center justify-end gap-2">
          <button type="button" onClick={onClose} className="mm-btn-secondary text-xs">
            {t.receipt.closeBtn}
          </button>
          <button
            type="button"
            onClick={() => window.print()}
            className="mm-btn-primary text-xs"
          >
            <Printer className="h-4 w-4" />
            <span>{t.receipt.printBtn}</span>
          </button>
        </div>
      }
    >
      <div id="agrimart-printable-receipt" className="space-y-4 text-sm text-slate-800">
        <div className="flex items-center justify-between gap-2 border-b border-forest-100 pb-3">
          <div>
            <p className="text-lg font-extrabold text-forest-900">Agrimart</p>
            <p className="text-xs text-slate-500">{t.receipt.modalSubtitle}</p>
          </div>
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-extrabold text-emerald-800">
            <CheckCircle2 className="h-3.5 w-3.5" />
            <span>{t.receipt.paidBadge}</span>
          </span>
        </div>

        <div className="flex items-center gap-2 rounded-xl border border-gold-300 bg-gold-50 px-3.5 py-2.5 text-xs font-bold text-gold-900">
          <ShieldCheck className="h-4 w-4 shrink-0 text-gold-700" />
          <span>{t.receipt.demoBanner}</span>
        </div>

        <div className="grid grid-cols-2 gap-3 rounded-xl border border-forest-100 bg-offwhite p-4 text-xs">
          <div>
            <p className="text-slate-500">{t.receipt.txRef}</p>
            <p className="font-mono font-bold text-forest-900 break-all">{txRef}</p>
          </div>
          <div>
            <p className="text-slate-500">{t.receipt.paymentRef}</p>
            <p className="font-mono font-bold text-slate-800">{payment.payment_reference}</p>
          </div>
          <div>
            <p className="text-slate-500">{t.receipt.orderNumber}</p>
            <p className="font-bold text-slate-800">{order.order_number}</p>
          </div>
          <div>
            <p className="text-slate-500">{t.receipt.dateLabel}</p>
            <p className="font-semibold text-slate-800">{formatDate(paidTimestamp, language)}</p>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3 rounded-xl border border-slate-100 bg-white p-4 text-xs">
          <div>
            <p className="text-slate-500">{t.receipt.farmerLabel}</p>
            <p className="font-bold text-slate-900">
              {order.farmer?.display_name ?? 'Verified Farmer'}
            </p>
          </div>
          <div>
            <p className="text-slate-500">{t.receipt.buyerLabel}</p>
            <p className="font-bold text-slate-900">
              {order.buyer.display_name}
              {order.buyer.business_name ? ` (${order.buyer.business_name})` : ''}
            </p>
          </div>
        </div>

        <div className="rounded-xl border border-forest-100 bg-white p-4 text-xs">
          <div className="flex items-center justify-between border-b border-slate-100 pb-2">
            <span className="text-slate-500">{t.receipt.cropLabel}</span>
            <span className="font-bold text-forest-900">
              {order.crop_name}
              {order.crop_variety ? ` (${order.crop_variety})` : ''}
            </span>
          </div>
          <div className="flex items-center justify-between border-b border-slate-100 py-2">
            <span className="text-slate-500">{t.receipt.qtyLabel}</span>
            <span className="font-semibold text-slate-800">
              {Number(order.quantity)} {order.unit}
            </span>
          </div>
          <div className="flex items-center justify-between border-b border-slate-100 py-2">
            <span className="text-slate-500">{t.receipt.unitPriceLabel}</span>
            <span className="font-semibold text-slate-800">
              {formatINR(Number(order.agreed_price_per_unit), language)}/{order.unit}
            </span>
          </div>
          <div className="flex items-center justify-between pt-2.5 text-sm">
            <span className="font-bold text-forest-900">{t.receipt.totalAmountLabel}</span>
            <span className="text-base font-extrabold text-forest">
              {formatINR(Number(payment.amount), language)}
            </span>
          </div>
        </div>
      </div>
    </Modal>
  );
};
