export function formatINR(amount: number): string {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(amount);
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
      return 'bg-gold-100 text-gold-700 border-gold-300';
    case 'delivered':
    case 'confirmed':
    case 'ready_for_pickup':
    case 'picked_up':
    case 'locked':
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

export function formatStatusLabel(status: string): string {
  return status
    .split('_')
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ');
}
