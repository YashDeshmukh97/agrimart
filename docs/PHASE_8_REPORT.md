# MandiMitra — Phase 8 Implementation Report
## Payment Gateway Integration & Transaction Settlement

**Date:** 2026-12-05  
**Phase:** Phase 8 — Payment Gateway Integration & Transaction Settlement  
**Database:** PostgreSQL 16 (`mandimitra-postgres`, Alembic `20261204_0005 (head)`)  
**Gateway:** Razorpay (Provider-abstracted, `PAYMENT_MODE=test` enforced by default)

---

## 1. Inspection Findings (Pre-Implementation Audit)

1. **Existing Database Structure:** `Order` ([order.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/order.py)) and `OrderHistory` existed from Phase 7; no `payments`, `payment_refunds`, or `payment_webhook_events` tables existed yet.
2. **Existing Payment Status Values:** `Order.payment_status` was locked via `ck_orders_payment_status` to `'pending_not_integrated'`.
3. **Existing Order Lifecycle:** Phase 7 implements `placed -> confirmed -> processing -> ready_for_pickup -> dispatched -> delivered -> completed` and eligible `cancelled` via [order_service.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/order_service.py), decoupled from payment collection.
4. **Cancellation & Inventory Behavior:** Orders may cancel only in `placed`, `confirmed`, or `processing`, acquiring `crop_listings -> orders` row locks and restoring deducted stock at most once (`inventory_restored = True`) without bypassing `archive_reason` locks.
5. **Gateway & Environment Status:** Zero payment gateway credentials (`RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`) or `backend/.env` existed locally. `httpx==0.28.1` was already installed in `requirements.txt`.

---

## 2. Selected Payment Gateway & Reason

- **Razorpay** (`PAYMENT_PROVIDER=razorpay`, **Test Mode** default) was selected as the primary Indian market gateway supporting INR (`paise`), UPI, cards, netbanking, HMAC-SHA256 Checkout signature verification, signed webhooks (`X-Razorpay-Signature`), and full/partial Refunds API.
- Integration uses `httpx` + Python standard-library `hmac`/`hashlib` behind an abstract `PaymentProvider` interface ([base.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/payment_providers/base.py)) cleanly decoupling routers/services from vendor transport details.

---

## 3. Payment Architecture

- **Provider Abstraction:** [base.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/payment_providers/base.py), [razorpay_provider.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/payment_providers/razorpay_provider.py), [\_\_init\_\_.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/payment_providers/__init__.py) (`get_payment_provider` DI).
- **Domain Service ([payment_service.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/payment_service.py)):** Handles server-derived paise calculation (`to_paise`), initiation idempotency & retry reuse, cryptographic verification + authoritative Razorpay fetch (`captured` required), raw-body webhook validation & deduplication, duplicate/post-cancel capture reconciliation, refund orchestration, paid-order cancellation coordination, and idempotent `Notification` alerts.
- **API Routers:** [payments.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/payments.py) (`/api/v1/payments/*`) and [farmer_payments.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/farmer_payments.py) (`/api/v1/farmer/payments`), registered in [router.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/router.py).

---

## 4. Database Models & Migration

- **New Models ([payment.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/payment.py)):**
  - `Payment` (`payments`): `PAY-YYYY-NNNNNN` sequence reference, INR `Numeric(14,2)` + `BigInteger` `amount_paise`, `UNIQUE(gateway_order_id)`, `UNIQUE(gateway_payment_id)`, `UNIQUE(idempotency_key)`, partial unique index `uq_payments_single_primary_capture_per_order` (`UNIQUE(order_id) WHERE is_primary_capture = true`), `needs_reconciliation` flag.
  - `PaymentRefund` (`payment_refunds`): `RFD-YYYY-NNNNNN` sequence reference, `UNIQUE(gateway_refund_id)`, `UNIQUE(idempotency_key)`, full/partial INR & paise validation.
  - `PaymentWebhookEvent` (`payment_webhook_events`): `UNIQUE(provider, event_id)` deduplicating replayed deliveries and storing scrubbed summaries.
- **Updated Model ([order.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/order.py)):** `Order.payment_status` default changed to `'pending'`, `ck_orders_payment_status` updated to allow `'pending'`, `'paid'`, `'failed'`, `'refund_pending'`, `'partially_refunded'`, `'refunded'`, `'reconciliation_required'`, `'pending_not_integrated'`.
- **Alembic Migration ([20261204_0005_payments_phase8_schema.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/alembic/versions/20261204_0005_payments_phase8_schema.py)):** Creates PostgreSQL `payment_reference_seq` & `refund_reference_seq`, migrates existing `'pending_not_integrated'` rows -> `'pending'`, creates the 3 payment tables, and passes `upgrade head -> downgrade 20261204_0004 -> upgrade head` on live PostgreSQL 16.

---

## 5. Payment & Order Synchronization Lifecycle

- New orders start with `Order.payment_status = 'pending'` and `Order.status = 'placed'`.
- **Payment Lifecycle:** `created` -> `authorized` (held, NOT marked paid) / `captured` -> `refund_pending` -> `partially_refunded` -> `refunded` (or `failed` / `cancelled`).
- **Separation of Payment & Fulfilment:** Matching `PROJECT_REQUIREMENTS.md` and Phase 7's non-gated farmer fulfilment workflow, `Order.status` (`placed -> confirmed -> processing -> ready_for_pickup -> dispatched -> delivered -> completed`) and `Order.payment_status` remain distinct state machines while surfacing verified payment badges directly to farmers. Payment capture never skips delivery confirmation or marks an order `delivered`/`completed`.
- **Cancelled / Paid Orders:** Cancelling a paid order triggers `coordinate_paid_order_cancellation` inside `order_service.cancel_order`, transitioning `Order.payment_status = 'refund_pending'` first (only updating to `'refunded'` upon gateway `'processed'` confirmation), preserving single-use `inventory_restored = True`, and leaving failed/deferred refunds retryable via `POST /api/v1/payments/{payment_id}/refunds`.
- **Late / Duplicate Captures:** If a verified capture arrives for an already `cancelled` order or an order that already holds `is_primary_capture = True`, the capture is saved with `is_primary_capture = False, needs_reconciliation = True`, `Order.payment_status` becomes `'reconciliation_required'`, cancelled orders remain cancelled (zero reactivation / zero stock re-deduction), and an actionable alert notification is created.

---

## 6. Refund Lifecycle

- Authorized actors (buyer/farmer of linked cancelled/reconciliation order, or admin) can initiate full or partial refunds via `POST /api/v1/payments/{payment_id}/refunds`.
- Server locks `orders -> payments -> payment_refunds`, computes `remaining_refundable = captured - sum(processed + pending refunds)`, rejects over-refunds (`409 REFUND_EXCEEDS_CAPTURED_AMOUNT`), honors `Idempotency-Key`, persists `'pending'` / `'processed'` / `'failed'` refund rows, and syncs asynchronous `refund.processed` / `refund.failed` webhook updates.

---

## 7. API Endpoints Implemented

| Endpoint | Access | Purpose |
| :--- | :--- | :--- |
| `GET /api/v1/payments/config` | Any | Non-secret mode (`test`/`live`), currency (`INR`), and key readiness flags |
| `POST /api/v1/payments/orders/{order_id}/initiate` | Buyer (Owner) | Create Razorpay order with server-derived `Order.total_amount` (or `503` if unconfigured) |
| `POST /api/v1/payments/verify` | Buyer (Owner) | Verify HMAC-SHA256 signature + fetch Razorpay status (`captured` required) |
| `POST /api/v1/payments/failure` | Buyer (Owner) | Record failed/dismissed Checkout attempt cleanly for retries |
| `GET /api/v1/payments/my` | Buyer | List buyer's paginated payment attempts & receipts |
| `GET /api/v1/payments/{payment_id}` | Buyer / Farmer / Admin | Sanitized payment detail & refund history |
| `POST /api/v1/payments/{payment_id}/refunds` | Buyer / Farmer / Admin | Initiate full/partial refund |
| `GET /api/v1/payments/{payment_id}/refunds` | Buyer / Farmer / Admin | List refund attempts for a payment |
| `GET /api/v1/farmer/payments` | Farmer | Read-only payment/refund status visibility for farmer's orders |
| `POST /api/v1/payments/webhooks/razorpay` | Razorpay (Signed) | Verify `X-Razorpay-Signature` over exact raw body + idempotent event processing |

---

## 8. Webhook & Cryptographic Signature Handling

- **Checkout Signature Verification:** `hmac.new(RAZORPAY_KEY_SECRET, f"{order_id}|{payment_id}", sha256)` verified with `hmac.compare_digest`.
- **Webhook Signature Verification:** Exact raw request body (`await request.body()`) hashed with `RAZORPAY_WEBHOOK_SECRET` via `hmac.compare_digest` against `X-Razorpay-Signature`; invalid signatures fail `401 INVALID_WEBHOOK_SIGNATURE`.
- **Supported Events:** `payment.authorized`, `payment.captured`, `payment.failed`, `refund.processed`, `refund.failed`. Unknown event types store `processing_status = 'ignored'` (`200 OK`). Duplicate deliveries hit `uq_webhook_provider_event_id` and return `processing_status = 'duplicate'` cleanly.

---

## 9. Security, Idempotency & Concurrency Controls

- **Zero Client Trust:** `InitiatePaymentRequest` sets `extra="forbid"`; payable `amount` and `amount_paise` are derived strictly from persisted `Order.total_amount` using `Decimal.quantize` (`ROUND_HALF_UP`).
- **Credential & PCI Hygiene:** Never collects card numbers, CVV, UPI PIN, or bank passwords (uses official `https://checkout.razorpay.com/v1/checkout.js`). Never stores/returns `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, card PANs, or buyer VPAs. Missing credentials raise `503 PAYMENT_GATEWAY_NOT_CONFIGURED`.
- **Test Mode Enforcement ([config.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/config.py)):** `PAYMENT_MODE=live` is blocked unless `APP_ENV=production` AND `PAYMENT_ALLOW_LIVE=true`; `rzp_live_*` keys are rejected when `PAYMENT_MODE=test`.
- **Strict Locking Hierarchy:** `crop_listings -> orders -> payments -> payment_refunds` eliminates deadlocks across cancellation, conversion, verify, webhook, and refund workers.

---

## 10. Environment Configuration & Test Mode Setup

See [backend/.env.example](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/.env.example):
```env
PAYMENT_PROVIDER=razorpay
PAYMENT_MODE=test
PAYMENT_ALLOW_LIVE=false
PAYMENT_CURRENCY=INR
RAZORPAY_KEY_ID=
RAZORPAY_KEY_SECRET=
RAZORPAY_WEBHOOK_SECRET=
```
To test live Razorpay Test Mode locally:
1. Create a Razorpay account and switch to **Test Mode** in the Razorpay Dashboard.
2. Generate Test API Keys (`rzp_test_...` + secret) under *Account & Settings -> API Keys* and copy into `backend/.env`.
3. Configure a webhook endpoint pointing to `<tunnel>/api/v1/payments/webhooks/razorpay` with events `payment.authorized`, `payment.captured`, `payment.failed`, `refund.processed`, `refund.failed`, and set `RAZORPAY_WEBHOOK_SECRET` in `backend/.env`.

---

## 11. Verification & Test Results

- **Backend Test Suite (`pytest -v`):** **`49 passed, 0 failed`** (`55.29s`), covering:
  - Phase 8 unit/integration tests ([test_payments_and_refunds.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_payments_and_refunds.py)): unconfigured `503` guard, initiation idempotency/retries, client amount tampering `422`, RBAC/IDOR `403`, real HMAC-SHA256 verification, wrong-amount/wrong-order/authorized-only rejection, duplicate verification idempotency, webhook raw-body signature rejection, duplicate & out-of-order webhook safety, late-capture reconciliation on cancelled orders, full & partial refunds, over-refund rejection `409`, gateway failure visibility & retry, and secret/PCI scrubbing.
  - Note: Razorpay HTTP REST calls in automated tests ran via `httpx.MockTransport` paired with **real** `hmac`/`hashlib` SHA-256 signatures and **real** PostgreSQL 16 concurrency.
- **PostgreSQL 16 Concurrency (`test_postgresql_phase8_payment_concurrency` in [test_postgres_concurrency.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_postgres_concurrency.py)):** Passed all races on live PostgreSQL 16 (`mandimitra_test_concurrency`): simultaneous initiation, simultaneous verify + `payment.captured` webhook + duplicate webhook, concurrent duplicate capture partial-unique enforcement, concurrent refunds, capture vs cancellation race, and late capture after cancellation.
- **Frontend Build:** `npm run typecheck` and `npm run build` passed cleanly (`0` errors, `7.50s`); source scan confirmed zero payment secrets in frontend code/bundles.
- **Live Browser E2E (`http://127.0.0.1:5173`):**
  - Buyer `9681111055` & Farmer `9681111041` created order `MM-2026-000003` (`₹4,400`), verified `OrderPaymentPanel` (`TEST MODE`, `Payment Pending`, unconfigured `503` protection on `Pay Now` with zero fake checkout modal), verified `हिन्दी` (`hi`) & `मराठी` (`mr`) UI switching, `375x812` mobile zero-overflow responsive layout, farmer read-only payment visibility (zero Pay/Mark-Paid buttons or secret fields), and `0` console/page/500 errors.

---

## 12. Known Limitations & Pre-Live Deployment Checklist

- **Unconfigured External Razorpay Test Credentials in Local Environment:** Because `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET` are unset in this environment, **live calls to `api.razorpay.com`, live `checkout.razorpay.com` modal payment completion, live Razorpay-signed webhook delivery, and live Razorpay Sandbox refund confirmation were NOT executed** and remain unverified against Razorpay's external servers.
- **Before Enabling Live Mode (`PAYMENT_MODE=live`):**
  1. Complete Razorpay KYC onboarding and verify merchant settlement bank account.
  2. Supply real Test Mode keys first and run full E2E (`Pay Now`, Checkout completion, webhook tunnel delivery, and refund API) against Razorpay Sandbox.
  3. Deploy over HTTPS only, configure `APP_ENV=production`, `PAYMENT_MODE=live`, `PAYMENT_ALLOW_LIVE=true`, `rzp_live_*` credentials, and strong 32+ char `JWT_SECRET_KEY`.
  4. Enable rate limiting / WAF on webhook & initiation endpoints and configure reconciliation alerts/admin workflow for `needs_reconciliation = true` payments.

---

**Phase 8 complete. Stopping for explicit approval before Phase 9.**
