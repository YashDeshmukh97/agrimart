# MandiMitra — Phase 7 Implementation Report
## Order Management & Transaction Processing

**Date:** 2026-12-05  
**Phase:** Phase 7 — Order Management & Transaction Processing  
**Database:** PostgreSQL 16 (`mandimitra-postgres`, Alembic `20261204_0004 (head)`)  
**Migration:** `20261204_0004_orders_phase7_schema.py` (extends `orders`, adds PostgreSQL sequence `order_number_seq`, creates append-only `order_history`)

---

## 1. Scope & Architecture Decisions

- **Real Database Persistence (Zero Mocks):** Every order creation, inventory deduction, sequential status transition, cancellation restoration, audit trail entry, and counterparty notification executes atomically against PostgreSQL (`SQLAlchemy 2.0`).
- **Scope Exclusions Preserved:** No payment gateways, escrow, refunds, wallets, UPI/cards, shipping carrier APIs, GPS tracking, PDF invoicing, GST/tax automation, AI/Gemini calls, external SMS/email, or Phase 8+ modules. All orders explicitly carry `payment_status = "pending_not_integrated"` with a clear UI explanation.
- **Canonical Parent-First Locking Order:**
  - Bid-to-order conversion acquires row locks strictly in `crop_listings -> bids -> orders` order (reusing `crop_service.lock_crop_for_transaction`), preventing deadlocks with Phase 4.1 archival/deletion and Phase 6 bidding transactions.
  - Status transitions and cancellations acquire row locks in `crop_listings -> orders` order.
- **Idempotency & Single-Conversion Integrity:**
  - Converting the same accepted bid repeatedly via `POST /api/v1/orders/from-bid/{bid_id}` checks for an existing `Order(bid_id=bid.id)` before running stock/status preconditions and returns `200 OK` with the existing order without double-deducting inventory.
  - Concurrent duplicate conversion requests serialize behind `crop_listings -> bids` locks and both resolve to the single `Order` (`bid_id UNIQUE`).
- **Zero-Stock & Archive-Lock Semantics:**
  - Deducting all remaining stock (`crop.quantity == 0`) transitions `crop_listings.status` to `"sold"`.
  - Cancellation (`placed`, `confirmed`, or `processing` only) atomically restores stock once (`inventory_restored = True`) and reactivates `crop.status = "active"` **only** if `crop.status == "sold"` and `crop.archive_reason is None` (historical/archived listings remain protected).

---

## 2. Database Models, Constraints & Alembic Migration

- **Model Changes ([order.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/order.py), [\_\_init\_\_.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/__init__.py)):**
  - Extended `Order` with snapshot, payment scope, inventory, and audit columns: `crop_category`, `crop_variety`, `crop_quality_grade`, `payment_status` (`ck_orders_payment_status`: `pending_not_integrated`), `inventory_deducted`, `inventory_restored`, `cancellation_reason`, `cancelled_by_id`, `cancelled_at`, `confirmed_at`, `completed_at`.
  - Updated `ck_orders_status` to support the Phase 7 lifecycle (`placed`, `confirmed`, `processing`, `ready_for_pickup`, `dispatched`, `delivered`, `completed`, `cancelled`) while retaining legacy values (`pending_confirmation`, `packed`, `in_transit`, `disputed`) for backward compatibility.
  - Created `OrderHistory` (`order_history` table) with `ck_order_history_actor_role` and `ix_order_history_order_created`.
- **Migration ([20261204_0004_orders_phase7_schema.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/alembic/versions/20261204_0004_orders_phase7_schema.py)):**
  - Creates PostgreSQL sequence `order_number_seq` (`MM-YYYY-NNNNNN` format via `nextval('order_number_seq')`), alters `orders`, and creates `order_history`.
  - Verified full round-trip on live PostgreSQL (`upgrade head -> downgrade 20261204_0003 -> upgrade head`).

---

## 3. Backend Services & API Endpoints

- **Schemas:**
  - Created [order.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/schemas/order.py): `ConvertBidToOrderRequest` (`extra="forbid"`), `OrderStatusUpdateRequest`, `OrderCancelRequest`, `OrderDecisionNoteRequest`, `OrderHistoryResponse`, `OrderSummaryResponse`, `OrderDetailResponse`.
  - Extended [bid.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/schemas/bid.py) and [bid_service.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/bid_service.py) with `order_id`, `order_number`, and accurate `awaiting_order_processing = (bid.status == "accepted" and bid.order is None)`.
- **Order Service ([order_service.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/order_service.py)):**
  - Implements atomic conversion (`convert_bid_to_order`), PostgreSQL `order_number_seq` numbering (`MM-YYYY-NNNNNN`), stock deduction, immutable snapshots, sequential farmer transitions (`placed -> confirmed -> processing -> ready_for_pickup -> dispatched -> delivered`), buyer receipt completion (`delivered -> completed`), eligible cancellation (`placed|confirmed|processing -> cancelled`) with single-use stock restoration, append-only `OrderHistory`, SQL pagination/filtering, non-PII public participant summaries, and atomic counterparty `Notification` records.
- **API Routers:**
  - Buyer & shared participant routes ([orders.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/orders.py)):
    - `POST /api/v1/orders/from-bid/{bid_id}`
    - `GET /api/v1/orders/my`
    - `GET /api/v1/orders/{order_id}`
    - `GET /api/v1/orders/{order_id}/history`
    - `POST /api/v1/orders/{order_id}/cancel`
    - `POST /api/v1/orders/{order_id}/confirm-receipt`
  - Farmer fulfilment routes ([farmer_orders.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/farmer_orders.py)):
    - `GET /api/v1/farmer/orders`
    - `GET /api/v1/farmer/orders/{order_id}`
    - `POST /api/v1/farmer/orders/{order_id}/confirm`
    - `POST /api/v1/farmer/orders/{order_id}/status`
  - Registered both routers in [router.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/router.py) and removed the `/orders` placeholder from [stubs.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/stubs.py).

---

## 4. Frontend Implementation

- **API Client, Formatters & Routes:**
  - Created [orders.ts](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/api/orders.ts); updated [bids.ts](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/api/bids.ts), [formatters.ts](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/utils/formatters.ts), [routeConfig.ts](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/routes/routeConfig.ts), and [App.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/App.tsx) (`ROUTES.BUYER.ORDER_DETAIL`, `ROUTES.FARMER.ORDER_DETAIL`).
- **Conversion & Order UIs:**
  - Updated [BuyerBidDetailPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/buyer/BuyerBidDetailPage.tsx) with the **Create Order** conversion panel (optional delivery address/district/state/logistics notes + confirmation modal) and order reference link once converted.
  - Updated [BuyerBidsPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/buyer/BuyerBidsPage.tsx), [FarmerBidDetailPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/farmer/FarmerBidDetailPage.tsx), and [BuyerDashboardPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/buyer/BuyerDashboardPage.tsx) with order links/badges.
  - Replaced the Phase 1 demo [OrdersPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/shared/OrdersPage.tsx) with live buyer/farmer order listing, status filtering, search, and pagination.
  - Built role-aware [OrderDetailPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/shared/OrderDetailPage.tsx) displaying locked crop/rate snapshots, `Pending (Not Integrated)` payment status notice, inventory deduction/restoration indicator, public non-PII counterparty card, append-only `OrderHistory` timeline, farmer sequential fulfilment actions, buyer `Confirm Delivery Receipt`, and eligible `Cancel Order` with `Ready for Pickup+` lock notice.
  - Updated [NotificationBell.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/components/ui/NotificationBell.tsx) to deep-link `reference_type === 'order'` notifications, and added full `orders` translations across `en`, `hi`, and `mr` in [translations.ts](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/i18n/translations.ts).

---

## 5. Verification & Test Evidence

### Backend Tests
- Added [test_orders_and_transactions.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_orders_and_transactions.py) (`3` integration tests covering conversion, stock deduction, snapshot immutability, idempotency, lifecycle transitions, notifications, cancellation stock restoration, archive lock preservation, and RBAC/IDOR isolation).
- Added `test_postgresql_phase7_order_concurrency` to [test_postgres_concurrency.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_postgres_concurrency.py) validating real multi-threaded PostgreSQL 16 races (duplicate conversion, competing orders overselling stock, confirm vs cancel, ready_for_pickup vs cancel, deliver vs confirm-receipt, double cancellation, and archive vs conversion).
- Updated [test_models_and_constraints.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_models_and_constraints.py), [test_migrations.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_migrations.py), and [test_startup_and_config.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_startup_and_config.py).
- **Full Backend Run (`pytest -v`):** **`45 passed, 0 failed`** (`27.95s` initial run + re-verified after final backend edits).

### Frontend Typecheck & Production Build
- `npm run typecheck` (`tsc --noEmit`) & `npm run build` (`tsc -b && vite build`): **Passed with 0 errors (`7.28s`)**, verified after the final [OrderDetailPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/shared/OrderDetailPage.tsx) update.

### Live Browser E2E Verification (`http://127.0.0.1:5173`)
- Converted Buyer `9681111055` accepted bid (`10 quintal @ ₹2,100`) into `MM-2026-000001` (`₹21,000`), verifying `Onion` (`c0b319fa-e37d-4564-a0e2-604b5805f846`) stock dropped from `20 quintal` -> `10 quintal` and persisted across page reload.
- Farmer `9681111041` verified unread order notification, non-PII buyer profile (`Priya Deshmukh / Sahyadri Agro Exports / Pune, Maharashtra`), and sequential progression `Placed -> Confirmed -> Processing -> Ready for Pickup` (verified `Cancel Order` button removed + lock notice rendered) `-> Dispatched -> Delivered`.
- Buyer confirmed receipt (`Delivered -> Completed`) with all 7 `OrderHistory` entries rendered chronologically.
- Placed and accepted a 2nd bid (`5 quintal @ ₹2,250`), converted to `MM-2026-000002` (stock `10 quintal -> 5 quintal`), cancelled with reason `"Logistics rescheduled"`, verified stock restored (`5 quintal -> 10 quintal`), and re-verified after patching terminal-card visibility that both `Cancelled` and `Inventory Restored on Cancel` render cleanly on `MM-2026-000002`.
- Verified `हिन्दी` (`hi`) and `मराठी` (`mr`) UI switching, `375x812` mobile viewport responsiveness (0 horizontal overflow), and `0` console/page/5xx errors.

### Documentation Updated
- [DATABASE_SCHEMA.md](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docs/DATABASE_SCHEMA.md) (Section 3.10 & Section 3.10b)
- [API_DOCUMENTATION.md](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docs/API_DOCUMENTATION.md) (Sections 2.7 & 2.8)
- [DEVELOPMENT_ROADMAP.md](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docs/DEVELOPMENT_ROADMAP.md) (Phase 7 marked Completed)
- [PHASE_7_REPORT.md](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docs/PHASE_7_REPORT.md) (this report)

---

**Ready for Phase 8 review upon user approval.**
