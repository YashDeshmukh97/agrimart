import { LanguageCode } from '../types';

export const INTL_LOCALES: Record<LanguageCode, string> = {
  en: 'en-IN',
  hi: 'hi-IN',
  mr: 'mr-IN',
};

export function getIntlLocale(language: LanguageCode = 'en'): string {
  return INTL_LOCALES[language] ?? INTL_LOCALES.en;
}

export function formatINR(amount: number, language: LanguageCode = 'en'): string {
  return new Intl.NumberFormat(getIntlLocale(language), {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(amount);
}

export function formatNumber(
  value: number,
  language: LanguageCode = 'en',
  options?: Intl.NumberFormatOptions
): string {
  return new Intl.NumberFormat(getIntlLocale(language), options).format(value);
}

export function formatDate(
  value: string | number | Date,
  language: LanguageCode = 'en',
  options: Intl.DateTimeFormatOptions = { day: '2-digit', month: 'short', year: 'numeric' }
): string {
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat(getIntlLocale(language), options).format(date);
}

export function getStatusBadgeStyle(status: string): string {
  switch (status) {
    case 'active':
    case 'verified':
    case 'accepted':
    case 'completed':
    case 'open':
    case 'paid':
    case 'captured':
    case 'processed':
    case 'refunded':
    case 'available':
    case 'clear':
    case 'success':
    case 'settled_manually':
      return 'bg-leaf-100 text-forest-800 border-leaf-200';
    case 'pending':
    case 'pending_confirmation':
    case 'pending_verification':
    case 'created':
    case 'authorized':
    case 'refund_pending':
    case 'partially_refunded':
    case 'requested':
    case 'awaiting_transporter':
    case 'assigned':
    case 'pickup_scheduled':
    case 'delivery_attempted':
    case 'busy':
    case 'placed':
    case 'processing':
    case 'countered':
    case 'bidding':
    case 'in_pool':
    case 'packed':
    case 'in_transit':
    case 'dispatched':
    case 'flagged':
    case 'under_review':
    case 'pending_settlement':
    case 'ready_for_manual_payout':
      return 'bg-gold-100 text-gold-700 border-gold-300';
    case 'delivered':
    case 'confirmed':
    case 'ready_for_pickup':
    case 'picked_up':
    case 'locked':
    case 'target_reached':
    case 'order_created':
      return 'bg-emerald-50 text-emerald-800 border-emerald-200';
    case 'rejected':
    case 'cancelled':
    case 'disputed':
    case 'expired':
    case 'failed':
    case 'suspended':
    case 'inactive':
    case 'offline':
    case 'reconciliation_required':
    case 'archived_by_admin':
    case 'failure':
      return 'bg-red-50 text-red-700 border-red-200';
    default:
      return 'bg-slate-100 text-slate-700 border-slate-200';
  }
}

const STATUS_LABELS: Record<string, { hi: string; mr: string }> = {
  active: { hi: 'सक्रिय', mr: 'सक्रिय' },
  draft: { hi: 'ड्राफ्ट', mr: 'मसुदा' },
  archived: { hi: 'संग्रहीत', mr: 'संग्रहित' },
  sold: { hi: 'बिक चुका', mr: 'विकलेले' },
  expired: { hi: 'समाप्त', mr: 'मुदत संपलेली' },
  reserved: { hi: 'आरक्षित', mr: 'राखीव' },
  in_pool: { hi: 'पूल में', mr: 'पूलमध्ये' },
  verified: { hi: 'सत्यापित', mr: 'पडताळलेले' },
  pending: { hi: 'लंबित', mr: 'प्रलंबित' },
  pending_verification: { hi: 'सत्यापन लंबित', mr: 'पडताळणी प्रलंबित' },
  pending_confirmation: { hi: 'पुष्टि लंबित', mr: 'पुष्टी प्रलंबित' },
  accepted: { hi: 'स्वीकृत', mr: 'स्वीकारलेले' },
  rejected: { hi: 'अस्वीकृत', mr: 'नाकारलेले' },
  countered: { hi: 'प्रति-प्रस्ताव', mr: 'प्रति-प्रस्ताव' },
  withdrawn: { hi: 'वापस लिया', mr: 'मागे घेतलेले' },
  placed: { hi: 'दर्ज', mr: 'नोंदवलेली' },
  confirmed: { hi: 'पुष्ट', mr: 'पुष्ट' },
  processing: { hi: 'प्रक्रिया में', mr: 'प्रक्रियेत' },
  ready_for_pickup: { hi: 'पिकअप के लिए तैयार', mr: 'उचलण्यासाठी तयार' },
  dispatched: { hi: 'भेजा गया', mr: 'पाठवलेले' },
  in_transit: { hi: 'मार्ग में', mr: 'वाहतुकीत' },
  picked_up: { hi: 'पिकअप पूर्ण', mr: 'उचललेले' },
  delivered: { hi: 'वितरित', mr: 'पोहोचवलेले' },
  completed: { hi: 'पूर्ण', mr: 'पूर्ण' },
  cancelled: { hi: 'रद्द', mr: 'रद्द' },
  paid: { hi: 'भुगतान पूर्ण', mr: 'पैसे भरलेले' },
  captured: { hi: 'प्राप्त', mr: 'प्राप्त' },
  failed: { hi: 'विफल', mr: 'अयशस्वी' },
  refund_pending: { hi: 'रिफंड लंबित', mr: 'परतावा प्रलंबित' },
  refunded: { hi: 'रिफंड पूर्ण', mr: 'परत केलेले' },
  open: { hi: 'खुला', mr: 'खुला' },
  locked: { hi: 'लॉक', mr: 'लॉक' },
  bidding: { hi: 'बोली चालू', mr: 'बोली सुरू' },
  target_reached: { hi: 'लक्ष्य पूर्ण', mr: 'लक्ष्य पूर्ण' },
  order_created: { hi: 'ऑर्डर बना', mr: 'ऑर्डर तयार' },
  clear: { hi: 'स्पष्ट', mr: 'पडताळलेले' },
  flagged: { hi: 'फ़्लैग किया गया', mr: 'चिन्हांकित' },
  under_review: { hi: 'समीक्षाधीन', mr: 'पुनरावलोकनाधीन' },
  pending_settlement: { hi: 'निपटान लंबित', mr: 'सेटलमेंट प्रलंबित' },
  ready_for_manual_payout: { hi: 'भुगतान हेतु तैयार', mr: 'पेआउटसाठी तयार' },
  settled_manually: { hi: 'निपटान पूर्ण', mr: 'मॅन्युअली सेटल' },
  available: { hi: 'उपलब्ध', mr: 'उपलब्ध' },
  busy: { hi: 'व्यस्त', mr: 'व्यस्त' },
  offline: { hi: 'ऑफलाइन', mr: 'ऑफलाइन' },
  awaiting_transporter: { hi: 'ट्रांसपोर्टर प्रतीक्षारत', mr: 'वाहतूकदार प्रतीक्षेत' },
  assigned: { hi: 'सौंपा गया', mr: 'नेमलेले' },
  pickup_scheduled: { hi: 'पिकअप निर्धारित', mr: 'पिकअप नियोजित' },
  delivery_attempted: { hi: 'डिलीवरी प्रयास', mr: 'डिलिव्हरी प्रयत्न' },
  suspended: { hi: 'निलंबित', mr: 'निलंबित' },
  inactive: { hi: 'निष्क्रिय', mr: 'निष्क्रिय' },
};

export function formatStatusLabel(status: string, language: LanguageCode = 'en'): string {
  if (language === 'hi' || language === 'mr') {
    const localized = STATUS_LABELS[status]?.[language];
    if (localized) return localized;
  }
  return status
    .split('_')
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ');
}
