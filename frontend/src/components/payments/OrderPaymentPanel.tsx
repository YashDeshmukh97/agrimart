import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  CreditCard,
  Loader2,
  Printer,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import { ApiError } from '../../api/client';
import { OrderDetail, OrderPaymentStatus } from '../../api/orders';
import {
  createPaymentRefund,
  getFarmerPayments,
  getMyBuyerPayments,
  getPaymentGatewayConfig,
  getPaymentRefunds,
  InitiatePaymentResponse,
  initiateOrderPayment,
  PaymentGatewayConfig,
  PaymentRefundItem,
  PaymentSummary,
  recordPaymentFailure,
  testCompleteOrderPayment,
  testInitiateOrderPayment,
  TestPaymentMethod,
  verifyOrderPayment,
} from '../../api/payments';
import { Modal } from '../ui/Modal';
import { PaymentReceiptModal } from './PaymentReceiptModal';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { formatDate, formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';
import { openRazorpayCheckout } from '../../utils/razorpay';

interface OrderPaymentPanelProps {
  order: OrderDetail;
  role: 'buyer' | 'farmer';
  onOrderUpdated: () => Promise<void> | void;
}

export function getLocalizedOrderPaymentLabel(
  paymentStatus: OrderPaymentStatus | string,
  paymentsT: {
    statusPending: string;
    statusPaid: string;
    statusFailed: string;
    statusRefundPending: string;
    statusPartiallyRefunded: string;
    statusRefunded: string;
    statusReconciliation: string;
  },
  fallbackNotIntegrated: string
): string {
  switch (paymentStatus) {
    case 'pending':
      return paymentsT.statusPending;
    case 'paid':
      return paymentsT.statusPaid;
    case 'failed':
      return paymentsT.statusFailed;
    case 'refund_pending':
      return paymentsT.statusRefundPending;
    case 'partially_refunded':
      return paymentsT.statusPartiallyRefunded;
    case 'refunded':
      return paymentsT.statusRefunded;
    case 'reconciliation_required':
      return paymentsT.statusReconciliation;
    case 'pending_not_integrated':
      return fallbackNotIntegrated;
    default:
      return formatStatusLabel(paymentStatus);
  }
}

export const OrderPaymentPanel: React.FC<OrderPaymentPanelProps> = ({
  order,
  role,
  onOrderUpdated,
}) => {
  const { t, language } = useLanguage();
  const { showToast } = useToast();

  const [gatewayConfig, setGatewayConfig] = useState<PaymentGatewayConfig | null>(null);
  const [payments, setPayments] = useState<PaymentSummary[]>([]);
  const [refundsByPayment, setRefundsByPayment] = useState<Record<string, PaymentRefundItem[]>>({});
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [paying, setPaying] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [gatewayErrorBanner, setGatewayErrorBanner] = useState<string | null>(null);

  const [refundModalPayment, setRefundModalPayment] = useState<PaymentSummary | null>(null);
  const [refundAmount, setRefundAmount] = useState('');
  const [refundReason, setRefundReason] = useState('');
  const [submittingRefund, setSubmittingRefund] = useState(false);

  const [testCheckoutInit, setTestCheckoutInit] = useState<InitiatePaymentResponse | null>(null);
  const [testMethod, setTestMethod] = useState<TestPaymentMethod>('upi');
  const [submittingTestOutcome, setSubmittingTestOutcome] = useState<'success' | 'failed' | null>(null);
  const [lastDemoSuccessRef, setLastDemoSuccessRef] = useState<string | null>(null);
  const [receiptOpen, setReceiptOpen] = useState(false);

  const loadPayments = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [cfg, pageRes] = await Promise.all([
        getPaymentGatewayConfig().catch(() => null),
        role === 'buyer'
          ? getMyBuyerPayments({ order_id: order.id, page_size: 20 })
          : getFarmerPayments({ order_id: order.id, page_size: 20 }),
      ]);
      if (cfg) {
        setGatewayConfig(cfg);
      }
      setPayments(pageRes.items);

      const capturedIds = pageRes.items
        .filter((p) =>
          ['captured', 'refund_pending', 'partially_refunded', 'refunded'].includes(p.status)
        )
        .map((p) => p.id);

      if (capturedIds.length > 0) {
        const entries = await Promise.all(
          capturedIds.map(async (pid) => {
            try {
              const items = await getPaymentRefunds(pid);
              return [pid, items] as const;
            } catch {
              return [pid, [] as PaymentRefundItem[]] as const;
            }
          })
        );
        const map: Record<string, PaymentRefundItem[]> = {};
        for (const [pid, list] of entries) {
          map[pid] = list;
        }
        setRefundsByPayment(map);
      } else {
        setRefundsByPayment({});
      }
    } catch (err) {
      setLoadError(err instanceof ApiError ? err.message : 'Unable to load payment records.');
    } finally {
      setLoading(false);
    }
  }, [order.id, role]);

  useEffect(() => {
    void loadPayments();
  }, [loadPayments]);

  const paymentAttemptStatusLabel = (status: string): string => {
    switch (status) {
      case 'created':
      case 'pending':
        return t.payments.attemptCreated;
      case 'authorized':
        return t.payments.attemptAuthorized;
      case 'captured':
        return t.payments.attemptCaptured;
      case 'failed':
        return t.payments.attemptFailed;
      case 'cancelled':
        return t.payments.attemptCancelled;
      case 'refund_pending':
        return t.payments.statusRefundPending;
      case 'partially_refunded':
        return t.payments.statusPartiallyRefunded;
      case 'refunded':
        return t.payments.statusRefunded;
      default:
        return formatStatusLabel(status);
    }
  };

  const canBuyerPay =
    role === 'buyer' &&
    order.status !== 'cancelled' &&
    order.status !== 'completed' &&
    (order.payment_status === 'pending' ||
      order.payment_status === 'failed' ||
      order.payment_status === 'pending_not_integrated');

  const isRetry =
    order.payment_status === 'failed' ||
    payments.some((p) => p.status === 'failed');

  const primaryCapture = payments.find((p) => p.is_primary_capture) ?? null;

  const useLocalTestCheckout =
    gatewayConfig?.mode === 'test' && !gatewayConfig.configured;

  const handlePayNow = async () => {
    if (paying || verifying) return;
    setPaying(true);
    setGatewayErrorBanner(null);

    try {
      if (useLocalTestCheckout) {
        const init = await testInitiateOrderPayment(order.id);
        setTestMethod('upi');
        setTestCheckoutInit(init);
        return;
      }

      const init = await initiateOrderPayment(order.id);
      setPaying(false);

      await openRazorpayCheckout(
        {
          key: init.gateway_key_id,
          amount: init.amount_paise,
          currency: init.currency,
          name: 'Agrimart',
          description: init.description,
          order_id: init.gateway_order_id,
          prefill: { name: init.buyer_name },
          theme: { color: '#174D35' },
          handler: (response) => {
            void (async () => {
              setVerifying(true);
              try {
                await verifyOrderPayment({
                  razorpay_order_id: response.razorpay_order_id,
                  razorpay_payment_id: response.razorpay_payment_id,
                  razorpay_signature: response.razorpay_signature,
                });
                showToast({
                  type: 'success',
                  title: t.payments.verifySuccessToast,
                  description: `${order.order_number} • ${formatINR(Number(order.total_amount))}`,
                });
                await loadPayments();
                await onOrderUpdated();
              } catch (err) {
                const msg =
                  err instanceof ApiError
                    ? err.message
                    : 'Payment verification could not be confirmed.';
                setGatewayErrorBanner(msg);
                showToast({
                  type: 'error',
                  title: t.payments.failureTitle,
                  description: msg,
                });
                await loadPayments();
                await onOrderUpdated();
              } finally {
                setVerifying(false);
              }
            })();
          },
          modal: {
            ondismiss: () => {
              void (async () => {
                await recordPaymentFailure({
                  gateway_order_id: init.gateway_order_id,
                  error_code: 'CHECKOUT_DISMISSED',
                  error_description: 'Buyer closed payment checkout before completion.',
                }).catch(() => undefined);
                setGatewayErrorBanner('Checkout closed before payment completion.');
                await loadPayments();
                await onOrderUpdated();
              })();
            },
          },
        },
        (failure) => {
          void (async () => {
            const desc =
              failure.error?.description || 'Payment declined or failed at gateway.';
            await recordPaymentFailure({
              gateway_order_id: failure.error?.metadata?.order_id || init.gateway_order_id,
              gateway_payment_id: failure.error?.metadata?.payment_id || null,
              error_code: failure.error?.code || 'GATEWAY_PAYMENT_FAILED',
              error_description: desc,
            }).catch(() => undefined);
            setGatewayErrorBanner(desc);
            showToast({
              type: 'error',
              title: t.payments.failureTitle,
              description: desc,
            });
            await loadPayments();
            await onOrderUpdated();
          })();
        }
      );
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.message
          : err instanceof Error
            ? err.message
            : 'Unable to initiate payment.';
      setGatewayErrorBanner(msg);
      showToast({
        type: 'error',
        title: t.payments.failureTitle,
        description: msg,
      });
      await loadPayments();
    } finally {
      setPaying(false);
    }
  };

  const handleSimulateTestPayment = async (outcome: 'success' | 'failed') => {
    if (!testCheckoutInit || submittingTestOutcome) return;
    setSubmittingTestOutcome(outcome);
    setGatewayErrorBanner(null);
    try {
      const detail = await testCompleteOrderPayment({
        gateway_order_id: testCheckoutInit.gateway_order_id,
        outcome,
        payment_method: testMethod,
      });
      setTestCheckoutInit(null);
      if (outcome === 'success') {
        const txRef = detail.gateway_payment_id ?? detail.payment_reference;
        setLastDemoSuccessRef(txRef);
        showToast({
          type: 'success',
          title: t.payments.testSuccessToast,
          description: `${txRef} • ${formatINR(Number(order.total_amount))}`,
        });
      } else {
        const failDesc = detail.failure_reason || t.payments.failureTitle;
        setGatewayErrorBanner(failDesc);
        showToast({
          type: 'error',
          title: t.payments.failureTitle,
          description: failDesc,
        });
      }
      await loadPayments();
      await onOrderUpdated();
    } catch (err) {
      const msg =
        err instanceof ApiError ? err.message : 'Unable to complete test payment simulation.';
      setGatewayErrorBanner(msg);
      showToast({
        type: 'error',
        title: t.payments.failureTitle,
        description: msg,
      });
      await loadPayments();
    } finally {
      setSubmittingTestOutcome(null);
    }
  };

  const openRefundModal = (payment: PaymentSummary) => {
    const remaining = Math.max(
      0,
      Number(payment.amount) - Number(payment.refunded_amount)
    );
    setRefundModalPayment(payment);
    setRefundAmount(remaining > 0 ? remaining.toFixed(2) : '');
    setRefundReason(order.cancellation_reason || '');
  };

  const handleSubmitRefund = async () => {
    if (!refundModalPayment || submittingRefund) return;
    setSubmittingRefund(true);
    try {
      await createPaymentRefund(refundModalPayment.id, {
        amount: refundAmount.trim() || undefined,
        reason: refundReason.trim() || null,
      });
      showToast({
        type: 'success',
        title: t.payments.refundSuccessToast,
        description: refundModalPayment.payment_reference,
      });
      setRefundModalPayment(null);
      setRefundAmount('');
      setRefundReason('');
      await loadPayments();
      await onOrderUpdated();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Refund Failed',
        description: err instanceof ApiError ? err.message : 'Unable to initiate refund.',
      });
      await loadPayments();
    } finally {
      setSubmittingRefund(false);
    }
  };

  return (
    <div className="mm-card p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <CreditCard className="h-4 w-4 text-forest" />
          <h2 className="text-base font-bold text-forest-900">{t.payments.sectionTitle}</h2>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {gatewayConfig && (
            <span className="rounded-full border border-forest-200 bg-forest-50 px-2.5 py-0.5 text-[11px] font-bold text-forest">
              {gatewayConfig.mode === 'test' ? t.payments.modeTestBadge : t.payments.modeLiveBadge}
            </span>
          )}
          <span
            className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(order.payment_status)}`}
          >
            {getLocalizedOrderPaymentLabel(
              order.payment_status,
              t.payments,
              t.orders.paymentNotIntegrated
            )}
          </span>
        </div>
      </div>

      {/* Test / Demo Checkout Notice when Razorpay keys are absent in test mode */}
      {role === 'buyer' && gatewayConfig && !gatewayConfig.configured && canBuyerPay && (
        gatewayConfig.mode === 'test' ? (
          <div className="rounded-xl border border-gold-300 bg-gold-50 p-3.5 text-xs text-gold-900">
            <p className="font-bold">{t.payments.testModeActiveTitle}</p>
            <p className="mt-1 text-gold-800">{t.payments.testModeActiveDesc}</p>
          </div>
        ) : (
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900">
            <p className="font-bold">{t.payments.gatewayNotConfiguredTitle}</p>
            <p className="mt-1 text-amber-800">{t.payments.gatewayNotConfiguredDesc}</p>
          </div>
        )
      )}

      {lastDemoSuccessRef && (
        <div className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
          <div>
            <p className="font-bold">{t.payments.testSuccessToast}</p>
            <p className="mt-0.5">
              {t.payments.testRefLabel}: <span className="font-mono font-bold">{lastDemoSuccessRef}</span>
            </p>
          </div>
        </div>
      )}

      {gatewayErrorBanner && (
        <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-800">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{gatewayErrorBanner}</span>
        </div>
      )}

      {/* Paid / Settlement Summary Card */}
      {primaryCapture && (
        <div className="space-y-3 rounded-xl border border-emerald-200 bg-emerald-50/70 p-3.5 text-xs">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div>
              <p className="text-slate-600">{t.payments.paymentRefLabel}</p>
              <p className="font-extrabold text-forest-900">{primaryCapture.payment_reference}</p>
            </div>
            <div>
              <p className="text-slate-600">{t.orders.totalAmountLabel}</p>
              <p className="font-extrabold text-forest">
                {formatINR(Number(primaryCapture.amount))}
              </p>
            </div>
            <div>
              <p className="text-slate-600">{t.payments.methodLabel}</p>
              <p className="font-bold uppercase text-slate-800">
                {primaryCapture.payment_method ?? 'Razorpay'}
              </p>
            </div>
            <div>
              <p className="text-slate-600">{t.payments.paidDateLabel}</p>
              <p className="font-semibold text-slate-800">
                {primaryCapture.captured_at
                  ? formatDate(primaryCapture.captured_at, language)
                  : '—'}
              </p>
            </div>
          </div>
          <div className="flex justify-end border-t border-emerald-200/70 pt-2.5">
            <button
              type="button"
              onClick={() => setReceiptOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-forest-200 bg-white px-3 py-1.5 text-xs font-bold text-forest transition hover:bg-forest-50"
            >
              <Printer className="h-3.5 w-3.5" />
              <span>{t.receipt.viewPrintBtn}</span>
            </button>
          </div>
        </div>
      )}

      {/* Buyer Pay Now / Retry / Refresh Controls */}
      {role === 'buyer' && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          {canBuyerPay ? (
            <button
              type="button"
              disabled={paying || verifying}
              onClick={() => void handlePayNow()}
              className="mm-btn-primary text-xs"
            >
              {(paying || verifying) ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : isRetry ? (
                <RotateCcw className="h-4 w-4" />
              ) : (
                <ShieldCheck className="h-4 w-4" />
              )}
              <span>
                {verifying
                  ? t.payments.verifyingBtn
                  : paying
                    ? t.payments.initiatingBtn
                    : isRetry
                      ? `${t.payments.retryPayBtn} (${formatINR(Number(order.total_amount))})`
                      : `${t.payments.payNowBtn} • ${formatINR(Number(order.total_amount))}`}
              </span>
            </button>
          ) : (
            <span />
          )}

          <button
            type="button"
            disabled={loading}
            onClick={() => void Promise.all([loadPayments(), onOrderUpdated()])}
            className="mm-btn-secondary text-xs"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>{t.payments.refreshStatusBtn}</span>
          </button>
        </div>
      )}

      {role === 'farmer' && (
        <p className="text-xs text-slate-600">{t.payments.farmerVisibilityNote}</p>
      )}

      {/* Payment & Refund History */}
      <div className="border-t border-slate-100 pt-3">
        <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">
          {t.payments.historyTitle}
        </h3>

        {loading && payments.length === 0 ? (
          <p className="mt-2 text-xs text-slate-500">{t.common.loadingData}</p>
        ) : loadError && payments.length === 0 ? (
          <div className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            <span>{loadError}</span>
            <button type="button" onClick={() => void loadPayments()} className="mm-btn-secondary py-1 text-xs">
              {t.common.retry}
            </button>
          </div>
        ) : payments.length === 0 ? (
          <p className="mt-2 text-xs text-slate-500">{t.payments.emptyHistory}</p>
        ) : (
          <div className="mt-3 space-y-2.5">
            {payments.map((p) => {
              const refunds = refundsByPayment[p.id] ?? [];
              const remainingRefundable =
                Number(p.amount) - Number(p.refunded_amount);
              const canShowRefundButton =
                ['captured', 'refund_pending', 'partially_refunded'].includes(p.status) &&
                remainingRefundable > 0 &&
                (order.status === 'cancelled' || p.needs_reconciliation);

              return (
                <div
                  key={p.id}
                  className="rounded-xl border border-slate-100 bg-offwhite/70 p-3 text-xs space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      {p.status === 'captured' || p.status === 'refunded' ? (
                        <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                      ) : p.status === 'failed' ? (
                        <XCircle className="h-4 w-4 text-red-600" />
                      ) : (
                        <CreditCard className="h-4 w-4 text-amber-600" />
                      )}
                      <span className="font-extrabold text-forest-900">
                        {p.payment_reference}
                      </span>
                      <span
                        className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-bold ${getStatusBadgeStyle(p.status)}`}
                      >
                        {paymentAttemptStatusLabel(p.status)}
                      </span>
                      {p.needs_reconciliation && (
                        <span className="rounded-full bg-red-100 px-2 py-0.5 text-[10px] font-bold text-red-800">
                          {t.payments.statusReconciliation}
                        </span>
                      )}
                    </div>
                    <span className="font-extrabold text-forest">
                      {formatINR(Number(p.amount))}
                    </span>
                  </div>

                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-600">
                    <span>{formatDate(p.created_at, language, { dateStyle: 'medium', timeStyle: 'short' })}</span>
                    {p.gateway_payment_id && (
                      <span>
                        {t.payments.gatewayPaymentIdLabel}: {p.gateway_payment_id}
                      </span>
                    )}
                    {p.payment_method && (
                      <span>
                        {t.payments.methodLabel}: {p.payment_method.toUpperCase()}
                      </span>
                    )}
                    {Number(p.refunded_amount) > 0 && (
                      <span className="font-semibold text-emerald-700">
                        {t.payments.refundedAmountLabel}: {formatINR(Number(p.refunded_amount))}
                      </span>
                    )}
                  </div>

                  {p.failure_reason && (
                    <p className="rounded-lg bg-red-50 px-2.5 py-1.5 text-[11px] text-red-700">
                      {p.failure_reason}
                    </p>
                  )}

                  {p.reconciliation_reason && (
                    <p className="rounded-lg bg-amber-50 px-2.5 py-1.5 text-[11px] text-amber-900">
                      {p.reconciliation_reason}
                    </p>
                  )}

                  {refunds.length > 0 && (
                    <div className="space-y-1.5 border-t border-slate-200/70 pt-2">
                      <p className="text-[11px] font-bold text-slate-600">
                        {t.payments.refundSectionTitle}
                      </p>
                      {refunds.map((rf) => (
                        <div
                          key={rf.id}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white px-2.5 py-1.5 text-[11px]"
                        >
                          <div>
                            <span className="font-bold text-slate-800">
                              {rf.refund_reference}
                            </span>
                            {rf.reason && (
                              <span className="ml-2 text-slate-500">({rf.reason})</span>
                            )}
                            {rf.failure_reason && (
                              <p className="text-red-600">{rf.failure_reason}</p>
                            )}
                          </div>
                          <div className="flex items-center gap-2">
                            <span className="font-bold text-slate-800">
                              {formatINR(Number(rf.amount))}
                            </span>
                            <span
                              className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-bold ${getStatusBadgeStyle(rf.status)}`}
                            >
                              {formatStatusLabel(rf.status)}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {canShowRefundButton && (
                    <div className="pt-1">
                      <button
                        type="button"
                        onClick={() => openRefundModal(p)}
                        className="mm-btn-secondary text-[11px] px-3 py-1.5 min-h-[34px]"
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        <span>{t.payments.initiateRefundBtn}</span>
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {primaryCapture && (
        <PaymentReceiptModal
          isOpen={receiptOpen}
          onClose={() => setReceiptOpen(false)}
          order={order}
          payment={primaryCapture}
        />
      )}

      {/* Agrimart Test Checkout Modal (Test / Demo Mode only) */}
      <Modal
        isOpen={Boolean(testCheckoutInit)}
        onClose={() => !submittingTestOutcome && setTestCheckoutInit(null)}
        title={t.payments.testCheckoutTitle}
        subtitle={t.payments.testCheckoutSubtitle}
        footer={
          <div className="flex w-full flex-wrap items-center justify-end gap-2">
            <button
              type="button"
              disabled={Boolean(submittingTestOutcome)}
              onClick={() => void handleSimulateTestPayment('failed')}
              className="inline-flex min-h-[40px] items-center justify-center gap-1.5 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2 text-xs font-bold text-red-700 transition hover:bg-red-100 disabled:opacity-50"
            >
              {submittingTestOutcome === 'failed' ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <XCircle className="h-4 w-4" />
              )}
              <span>
                {submittingTestOutcome === 'failed'
                  ? t.payments.simulatingBtn
                  : t.payments.simulateFailBtn}
              </span>
            </button>
            <button
              type="button"
              disabled={Boolean(submittingTestOutcome)}
              onClick={() => void handleSimulateTestPayment('success')}
              className="mm-btn-primary text-xs"
            >
              {submittingTestOutcome === 'success' ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <CheckCircle2 className="h-4 w-4" />
              )}
              <span>
                {submittingTestOutcome === 'success'
                  ? t.payments.simulatingBtn
                  : t.payments.simulateSuccessBtn}
              </span>
            </button>
          </div>
        }
      >
        {testCheckoutInit && (
          <div className="space-y-4 text-sm text-slate-700">
            <div className="flex items-center gap-2 rounded-xl border border-gold-300 bg-gold-50 px-3.5 py-2.5 text-xs font-bold text-gold-900">
              <ShieldCheck className="h-4 w-4 shrink-0 text-gold-700" />
              <span>{t.payments.testCheckoutBanner}</span>
            </div>

            <div className="grid grid-cols-2 gap-3 rounded-xl border border-forest-100 bg-offwhite p-3.5 text-xs">
              <div>
                <p className="text-slate-500">Order</p>
                <p className="font-bold text-forest-900">{testCheckoutInit.order_number}</p>
                <p className="mt-0.5 text-slate-600">{order.crop_name}</p>
              </div>
              <div className="text-right">
                <p className="text-slate-500">{t.orders.totalAmountLabel}</p>
                <p className="text-base font-extrabold text-forest">
                  {formatINR(Number(testCheckoutInit.amount))}
                </p>
                <p className="mt-0.5 font-mono text-[11px] text-slate-500">
                  {testCheckoutInit.payment_reference}
                </p>
              </div>
            </div>

            <div>
              <p className="mb-2 text-xs font-bold text-slate-700">{t.payments.testMethodLabel}</p>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                {(
                  [
                    { id: 'upi', label: t.payments.testMethodUpi },
                    { id: 'card', label: t.payments.testMethodCard },
                    { id: 'netbanking', label: t.payments.testMethodNetbanking },
                  ] as const
                ).map((methodOption) => (
                  <button
                    key={methodOption.id}
                    type="button"
                    disabled={Boolean(submittingTestOutcome)}
                    onClick={() => setTestMethod(methodOption.id)}
                    className={`rounded-xl border px-3 py-2.5 text-left text-xs font-bold transition ${
                      testMethod === methodOption.id
                        ? 'border-forest bg-forest-50 text-forest-900 shadow-sm'
                        : 'border-slate-200 bg-white text-slate-700 hover:border-forest-200'
                    }`}
                  >
                    {methodOption.label}
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        isOpen={Boolean(refundModalPayment)}
        onClose={() => !submittingRefund && setRefundModalPayment(null)}
        title={t.payments.initiateRefundBtn}
        footer={
          <>
            <button
              type="button"
              disabled={submittingRefund}
              onClick={() => setRefundModalPayment(null)}
              className="mm-btn-secondary"
            >
              {t.orders.cancelAction}
            </button>
            <button
              type="button"
              disabled={submittingRefund}
              onClick={() => void handleSubmitRefund()}
              className="mm-btn-primary"
            >
              {submittingRefund && <Loader2 className="h-4 w-4 animate-spin" />}
              <span>{t.orders.confirmAction}</span>
            </button>
          </>
        }
      >
        <div className="space-y-3 text-sm text-slate-700">
          {refundModalPayment && (
            <p className="text-xs text-slate-600">
              {refundModalPayment.payment_reference} •{' '}
              {formatINR(
                Number(refundModalPayment.amount) -
                  Number(refundModalPayment.refunded_amount)
              )}
            </p>
          )}
          <div>
            <label
              htmlFor="refund-amount-input"
              className="mb-1 block text-xs font-semibold text-slate-600"
            >
              {t.payments.refundAmountLabel}
            </label>
            <input
              id="refund-amount-input"
              type="number"
              step="0.01"
              min="1"
              value={refundAmount}
              onChange={(e) => setRefundAmount(e.target.value)}
              className="mm-input"
            />
          </div>
          <div>
            <label
              htmlFor="refund-reason-input"
              className="mb-1 block text-xs font-semibold text-slate-600"
            >
              {t.payments.refundReasonLabel}
            </label>
            <input
              id="refund-reason-input"
              type="text"
              maxLength={500}
              value={refundReason}
              onChange={(e) => setRefundReason(e.target.value)}
              placeholder={t.payments.refundReasonPlaceholder}
              className="mm-input"
            />
          </div>
        </div>
      </Modal>
    </div>
  );
};
