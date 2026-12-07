# MandiMitra — Phase 6 Implementation Report
## Bidding & Price Negotiation System

**Date:** 2026-12-05  
**Phase:** Phase 6 — Bidding & Price Negotiation System  
**Database:** PostgreSQL 16 (`mandimitra-postgres`, Alembic `20261204_0003 (head)`)  
**Migration Required:** **No new database migration was required.** `bids`, `bid_negotiations`, and `notifications` tables, constraints (`ck_bid_target_xor`, `ck_bids_status`, `ck_bid_negotiations_action`), and indexes already existed in `20261204_0003 (head)`.

---

## 1. Inspection & Architecture Decisions

- **Existing Bidding Infrastructure Reused:**
  - `Bid` and `BidNegotiation` models in [bid.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/bid.py) and `Notification` in [system.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/system.py).
  - Canonical row lock `crop_service.lock_crop_for_transaction(db, crop_id)` in [crop_service.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/crop_service.py).
- **Parent-First Locking Protocol (`crop_listings -> bids -> bid_negotiations`):**
  - Every write operation (`place_bid`, `withdraw_bid`, `submit_buyer_counteroffer`, `accept_farmer_counteroffer`, `reject_farmer_counteroffer`, `accept_bid_by_farmer`, `reject_bid_by_farmer`, `submit_farmer_counteroffer`) acquires `FOR UPDATE` on the parent `crop_listings` row FIRST, then `FOR UPDATE` on the `bids` row SECOND, then inserts an immutable `BidNegotiation` row and counterparty `Notification` inside one atomic database transaction.
- **Immutability & Turn Semantics:**
  - `bid_negotiations` rows are insert-only (`offer`, `counter`, `accept`, `reject`, `withdraw`) with no update/delete endpoints.
  - Accepted bids set `status = "accepted"` and `awaiting_order_processing = True` without creating `Order` rows or deducting `crop_listings.quantity` (reserved for Phase 7).
  - Buyer counteroffer responses validate `negotiation_id` against the latest chronological negotiation event (`409 STALE_NEGOTIATION_STATE` on stale turns).

---

## 2. New and Modified Files

### Backend
- **Created:**
  - [bid.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/schemas/bid.py) — Request/response DTOs (`PlaceBidRequest`, `CounterofferRequest`, `BidDecisionRequest`, `BidSummaryResponse`, `BidDetailResponse`, `BidNegotiationResponse`, `PublicBuyerSummary`).
  - [notification.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/schemas/notification.py) — `NotificationResponse`, `NotificationListResponse`.
  - [notification_service.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/notification_service.py) — Atomic notification creation, user-scoped list/unread count, single & bulk mark-read.
  - [bid_service.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/bid_service.py) — Full state machine, turn validation, parent-first locking (`_lock_crop_and_bid`), privacy-safe counterparty summaries, and immutable history queries.
  - [bids.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/bids.py) — Buyer `/api/v1/bids/*` + participant `/api/v1/bids/{bid_id}/history`.
  - [farmer_bids.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/farmer_bids.py) — Farmer `/api/v1/farmer/bids/*`.
  - [notifications.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/notifications.py) — `/api/v1/notifications/*`.
  - [test_bidding_and_negotiation.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_bidding_and_negotiation.py) — Functional, RBAC, privacy, expiry, and multi-round negotiation tests.
- **Modified:**
  - [router.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/router.py) & [stubs.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/stubs.py) — Replaced `/bids` and `/notifications` stubs with live routers.
  - [test_startup_and_config.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_startup_and_config.py) — Updated OpenAPI route assertions.
  - [test_postgres_concurrency.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_postgres_concurrency.py) — Added `test_postgresql_phase6_bidding_concurrency` testing all 7 concurrency races on real PostgreSQL 16.

### Frontend
- **Created:**
  - [bids.ts](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/api/bids.ts) & [notifications.ts](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/api/notifications.ts)
  - [NegotiationTimeline.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/components/bidding/NegotiationTimeline.tsx)
  - [NotificationBell.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/components/ui/NotificationBell.tsx)
  - [BuyerBidDetailPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/buyer/BuyerBidDetailPage.tsx)
  - [FarmerBidsPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/farmer/FarmerBidsPage.tsx) & [FarmerBidDetailPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/farmer/FarmerBidDetailPage.tsx)
- **Modified:**
  - [CropDetailPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/shared/CropDetailPage.tsx) — Live Place Bid form (`POST /api/v1/bids`) replacing Phase 6 placeholder.
  - [BuyerBidsPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/buyer/BuyerBidsPage.tsx) — Live `/api/v1/bids/my` filters, search, pagination, and negotiation links.
  - [FarmerDashboardPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/farmer/FarmerDashboardPage.tsx) — Added live `Incoming Buyer Bids` section and `Incoming Bids` CTA.
  - [Navbar.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/components/layout/Navbar.tsx), [routeConfig.ts](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/routes/routeConfig.ts), [App.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/App.tsx), and [translations.ts](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/i18n/translations.ts) (`en`/`hi`/`mr`).

### Documentation
- Updated [API_DOCUMENTATION.md](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docs/API_DOCUMENTATION.md), [DEVELOPMENT_ROADMAP.md](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docs/DEVELOPMENT_ROADMAP.md), and created [PHASE_6_REPORT.md](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docs/PHASE_6_REPORT.md).

---

## 3. Verification Results

- **Backend Full Pytest + PostgreSQL 16 Concurrency Suite (`.\.venv\Scripts\python.exe -m pytest -v`):**
  - **41 passed, 0 failed** (`21.51s`), including all 7 PostgreSQL row-locking races in `test_postgresql_phase6_bidding_concurrency`:
    1. Two simultaneous buyer bids on the same crop.
    2. Farmer `accept` vs. buyer `withdraw` race.
    3. Two simultaneous farmer counteroffer requests.
    4. Buyer revised offer vs. farmer `reject` race.
    5. Listing archived vs. simultaneous `place_bid`.
    6. Listing becoming `sold`/unavailable before farmer `accept`.
    7. Repeated simultaneous `accept` requests (3 concurrent threads, strictly 1 winner).
- **Frontend Typecheck & Production Build (`npm run typecheck; npm run build`):**
  - **Passed** (`exit code 0`, `2055` modules transformed, built in `6.86s`).
- **Live Browser E2E Verification (`http://localhost:5173/` -> `http://127.0.0.1:8000` -> PostgreSQL 16):**
  - Buyer (`9681111055`) submitted 2 bids on Kisan Patil's `Onion (Red Nashik)` listing, tested search/status filters on `/buyer/bids`, and withdrew Bid 2.
  - Farmer (`9681111041`) observed `Bids & Orders` KPI and `Latest Incoming Price Offers` on `/farmer/dashboard`, verified unread Notification Bell alert, inspected Buyer Public Profile (zero PII), and countered at `₹2,150/quintal`.
  - Buyer verified counteroffer Notification Bell alert, submitted a revised offer (`₹2,100/quintal`), and Farmer accepted it — confirming all 4 immutable negotiation events persisted in PostgreSQL, `"Accepted Agreement — Awaiting Order Processing (Phase 7)"` rendered with actions disabled, `Onion` stock remained `20 quintal`, `हिन्दी` switching worked cleanly, and **0 console errors** / **0 uncaught page errors** occurred.

---

## 4. Known Limitations & Next Phase

- **Limitations:** Accepted agreements await Phase 7 (`Order` creation and inventory deduction); collective Group Selling pools (`/pools`) remain stubbed for Phase 7+.
- **Recommended Next Phase:** **Phase 7 — Order Management & Group Selling Execution**, enforcing `crop_service.lock_crop_for_transaction(db, crop_id)` when converting accepted bids or direct buys into orders and deducting listing quantity.
