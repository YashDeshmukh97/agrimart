# MandiMitra — Phased Development Roadmap

**Version:** 1.0 (Phase 0 Baseline)  
**Workflow Rule:** Each phase concludes with verification tests and documentation updates before progressing to the next phase.

---

## Pre-Phase 1 & Pre-Phase 2 Environment Prerequisites

Based on Phase 0 workspace inspection (`c:\Users\Yash Deshmukh\OneDrive\Desktop\agritech`):
- **Ready Now:** Node.js (`v24.21.0`), npm (`11.19.0`), Git, Docker CLI. (Phase 1 Frontend Foundation can begin immediately.)
- **Needed Before Phase 2 (Backend & Database):**
  - Install **Python 3.11+** (and `pip` / `uv`), OR run backend inside a Python container.
  - Start **PostgreSQL 15/16** locally or via Docker (`docker-compose.yml` for local dev Postgres).
- **Needed Before Phase 9 (AI Chatbot):**
  - Valid `GEMINI_API_KEY` configured in `backend/.env` (never committed).
- **Needed Before Phase 11 (Android APK Packaging):**
  - Android Studio / Android SDK Platform Tools (`adb`), Build Tools, and **JDK 17 or JDK 21** (explicitly configured for Gradle, since host currently has Java 26 on PATH).

---

## Phase Breakdown

### Phase 0: Architecture and Planning *(Current Phase — Complete)*
- **Deliverables:**
  - `docs/PROJECT_REQUIREMENTS.md`
  - `docs/SYSTEM_ARCHITECTURE.md`
  - `docs/DATABASE_SCHEMA.md`
  - `docs/API_DOCUMENTATION.md`
  - `docs/DEVELOPMENT_ROADMAP.md`
- **Exit Gate:** User review and explicit approval of Phase 0 architecture, schema, and API contracts.

---

### Phase 1: Frontend Foundation
- **Goals:** Scaffold React + TypeScript + Vite + Tailwind CSS + React Router + PWA + Multilingual i18n (`en`, `hi`, `mr`) + Design System.
- **Deliverables:**
  - `frontend/` initialized with Vite React-TS, Tailwind theme (`Forest Green`, `Leaf Green`, `Off White`, `Harvest Gold`), `Noto Sans Devanagari` + `Inter` fonts.
  - Reusable UI library (`Button`, `Card`, `Input`, `Select`, `Badge`, `Modal`, `Spinner`, `EmptyState`, `ErrorBanner`, `DemoBadge`).
  - Responsive `AppShell` (Desktop Sidebar/TopNav + Mobile BottomNav + LanguageSwitcher).
  - Public **Landing Page** (`/`) with multilingual switching, sample `DEMO DATA` highlights, and role CTAs.
  - PWA manifest & service worker setup (`vite-plugin-pwa`).
- **Verification Gate:** `npm run typecheck`, `npm run build`, responsive viewport inspection (mobile 375px + desktop 1280px).

---

### Phase 2: Backend and Database
- **Goals:** Scaffold FastAPI backend, PostgreSQL connection, SQLAlchemy 2.0 models, Alembic migrations, and idempotent demo data seeder.
- **Deliverables:**
  - `backend/` project layout, `.env.example`, `pydantic-settings` config, CORS middleware, error handlers.
  - All 15 SQLAlchemy models matching `docs/DATABASE_SCHEMA.md` + initial Alembic migration.
  - `GET /api/v1/health` verifying live PostgreSQL connectivity.
  - `backend/app/seed/demo_data.py` seeding mandis, 30-day mandi price history, sample farmers/buyers/listings/pools clearly marked `is_demo=True`, plus an initial Admin user.
- **Verification Gate:** Alembic migration up/down clean, `/health` returns 200 OK with PostgreSQL connected, pytest smoke tests pass.

---

### Phase 3: Authentication & User Profile
- **Goals:** End-to-end JWT authentication, RBAC guards, and Profile management (Module 2 & Module 14).
- **Deliverables:**
  - Backend: `/auth/register`, `/auth/login`, `/auth/refresh`, `/auth/me`, `/profile/*` endpoints, password hashing, `get_current_user` & `require_roles` dependencies.
  - Frontend: `AuthContext`, `LoginPage`, `RegisterPage`, `ProtectedRoute`, `RoleGuard`, `ProfilePage` with Leaflet farm/warehouse pin picker and language preference sync.
- **Verification Gate:** Pytest tests for registration validation, login, invalid credentials, token refresh, role rejection (`403`), and profile updates; frontend auth flow test.

---

### Phase 4: Farmer Dashboard & Crop Management
- **Goals:** Complete Farmer workflow for listing produce and viewing farmer KPIs (Module 3 & Module 5).
- **Deliverables:**
  - Backend: `/crops` CRUD + status transitions + ownership enforcement + farmer dashboard stats summary.
  - Frontend: `FarmerDashboardPage`, `CropManagementPage` (create/edit/archive crop listings, Leaflet location picker, image URL/upload handling, status filters, loading/empty/error states).
- **Verification Gate:** Pytest CRUD + ownership authorization tests; frontend form validation and crop lifecycle verification.

---

### Phase 5: Buyer Dashboard & Agricultural Marketplace
- **Goals:** Complete authenticated Buyer discovery experience backed by live PostgreSQL queries (Module 4 & Module 6).
- **Deliverables:**
  - Backend: `/buyer/dashboard/summary`, `/buyer/dashboard/recent-crops`, `/marketplace/crops`, `/marketplace/crops/{crop_id}` (safe non-PII farmer profile + optional nearby mandi benchmark), `/marketplace/categories`.
  - Frontend: `BuyerDashboardPage`, `MarketplacePage` (search, multi-filters, sorting, URL query sync, pagination, `DEMO DATA` badges), `CropDetailPage`.
- **Verification Gate:** Pytest eligibility/filter/sort/pagination/privacy/benchmark/SQL aggregation tests; PostgreSQL integration verification; frontend typecheck, build, and live buyer E2E regression.

---

### Phase 6: Bidding & Price Negotiation System (Completed)
- **Goals:** Connect buyers and farmers through real, database-backed bidding and immutable multi-round price negotiation (Module 8 + Buyer/Farmer Notifications).
- **Deliverables:**
  - Backend: `/bids` (`place`, `my`, `{id}`, `history`, `withdraw`, `counteroffers`, `counteroffers/{neg_id}/accept|reject`), `/farmer/bids` (incoming list, detail, `accept`, `reject`, `counteroffers`), `/notifications` (list, mark-read, mark-all-read), enforcing canonical `crop_listings -> bids -> bid_negotiations` lock ordering via `crop_service.lock_crop_for_transaction`. Accepted agreements are recorded cleanly awaiting Phase 7 order processing.
  - Frontend: Live Place Bid form on `CropDetailPage`, `BuyerBidsPage`, `BuyerBidDetailPage`, `FarmerBidsPage`, `FarmerBidDetailPage`, Incoming Bids table on `FarmerDashboardPage`, live `NotificationBell` in `Navbar`, and `en`/`hi`/`mr` translations.
- **Note:** Collective Group Selling (`/pools`) and Order creation/stock deduction (`/orders`) are scheduled for Phase 7.

---

### Phase 7: Order Management & Transaction Processing (Completed)
- **Goals:** Connect accepted bids to persistent agricultural orders with atomic inventory deduction, sequential fulfilment tracking, cancellation stock restoration, and append-only audit trails (Module 9 + Order Notifications).
- **Deliverables:**
  - Database & Alembic (`20261204_0004`): Extended `orders` with snapshot/audit/payment/inventory columns, PostgreSQL sequence `order_number_seq` (`MM-YYYY-NNNNNN`), and append-only `order_history` table.
  - Backend: `/orders/from-bid/{bid_id}` (idempotent + canonical `crop_listings -> bids -> orders` row locking), `/orders/my`, `/orders/{id}`, `/orders/{id}/history`, `/orders/{id}/cancel`, `/orders/{id}/confirm-receipt`, and `/farmer/orders` (`""`, `{id}`, `confirm`, `status`), strictly marking `payment_status = 'pending_not_integrated'`.
  - Frontend: `OrdersPage`, `OrderDetailPage` (role-aware fulfilment controls, receipt confirmation, cancellation lock enforcement, timeline, `en`/`hi`/`mr` i18n), conversion UI on `BuyerBidDetailPage`, order links on `BuyerBidsPage`/`FarmerBidDetailPage`/`BuyerDashboardPage`, and `NotificationBell` order deep links.
- **Verification Gate:** Unit/integration tests for conversion, sequential transitions, cancellation restoration, archive locks, and IDOR isolation; live PostgreSQL concurrency tests (`45/45` pytest passing); TypeScript/Vite build; live browser E2E verification across `1280px` & `375px`.

---

### Phase 8: Payment Gateway Integration & Transaction Settlement (Completed)
- **Goals:** Real database-backed Razorpay Test Mode payment integration, server-side cryptographic signature verification, raw-body webhook idempotency, payment retries, duplicate-capture protection, and refund coordination.
- **Deliverables:**
  - Database & Alembic (`20261204_0005`): Added `payments` (with partial unique index `uq_payments_single_primary_capture_per_order`), `payment_refunds`, `payment_webhook_events`, `payment_reference_seq`/`refund_reference_seq`, and synchronized `orders.payment_status`.
  - Backend: Provider abstraction in `payment_providers/razorpay_provider.py` + REST APIs under `/api/v1/payments/*` and `/api/v1/farmer/payments` + cancellation-refund coordination in `order_service.cancel_order`.
  - Frontend: `OrderPaymentPanel` + `Checkout.js` loader (`razorpay.ts`), localized payment/refund statuses (`en`/`hi`/`mr`), retry history, and farmer read-only payment visibility.
- **Verification Gate:** Payment/refund/webhook functional & security tests (`49/49` pytest passing including real PostgreSQL 16 concurrency races via cryptographic transport doubles), `tsc`/`vite build`, and live Chromium E2E verification (`503` unconfigured protection, farmer read-only privacy, i18n, `375px`). External live Razorpay Sandbox execution awaiting `rzp_test_` keys in `.env`.

---

### Phase 9: Logistics & Delivery Management
- **Goals:** End-to-end pickup (`buyer_pickup`) and transporter-assisted (`transporter_delivery`) fulfillment with buyer address book, immutable address snapshots, admin-controlled transporter onboarding & dispatch, proof recording, and PostgreSQL concurrency protection.
- **Deliverables:**
  - Database & Alembic (`20261204_0006`): Extended `ck_users_role` (`'transporter'`), created `transporter_profiles`, `buyer_addresses`, `deliveries` (with `delivery_reference_seq` & `uq_deliveries_single_active_per_order`), `delivery_history`, and `delivery_proofs` (`uq_delivery_proof_actor_stage`).
  - Backend: Role-scoped REST APIs across `/buyer/addresses`, `/orders/{id}/delivery`, `/deliveries/*`, `/farmer/deliveries/*`, `/transporter/*`, and `/admin/deliveries/*` + `/admin/transporters/*`; `logistics_service.py` enforcing canonical row locking, overlap checks, transporter commercial-data non-exposure, and cancel coordination with `order_service.cancel_order`.
  - Frontend: `OrderDeliveryPanel`, `DeliveriesPage`, `DeliveryDetailPage`, `TransporterDashboardPage`, `AdminLogisticsPage`, Transporter Profile view card, and localized `en`/`hi`/`mr` navigation and logistics workflows.
- **Verification Gate:** Alembic reversible migration verified on PostgreSQL 16; full pytest regression (`53 passed`) + PostgreSQL 16 7-scenario logistics concurrency suite; clean Vite TypeScript build; live Chromium E2E across Farmer, Buyer, Admin, and Transporter flows.

---

### Phase 10: Admin Control Center, Platform-Wide Testing & Security Hardening (Completed)
- **Goals:** Centralized operational Admin Control Center (Module 12), HTTP/audit security hardening, PostgreSQL 16 query/index/concurrency audit, and cross-role E2E regression.
- **Deliverables:**
  - Database & Alembic (`20261204_0007`): Added `request_id`, `outcome`, and indexes to `admin_audit_logs`, moderation columns/indexes to `crop_listings`, and reporting indexes on `bids`/`payments`.
  - Backend: `SecurityHardeningMiddleware` (security headers, request correlation ID, body size cap, process-local sliding-window rate limiter), `audit_service` metadata redaction, and full `/api/v1/admin/*` APIs (`dashboard`, `analytics`, `users`, `farmers`, `buyers`, `crops`, `orders`, `bids`, `payments`, `audit-logs`, `reports` + formula-safe CSV export).
  - Frontend: Replaced all Phase 1 Admin stubs with database-backed workspace pages (`/admin/dashboard`, `/admin/users`, `/admin/farmers`, `/admin/buyers`, `/admin/crops`, `/admin/orders`, `/admin/bids`, `/admin/payments`, `/admin/audit-logs`, `/admin/reports`, `/admin/analytics`, plus Phase 9 `/admin/logistics` & `/admin/transporters`), `RouteErrorBoundary`, confirmation dialogs with reasons, and full `en`/`hi`/`mr` translations.
- **Verification Gate:** Alembic `20261204_0007` upgrade/downgrade/upgrade verified on PostgreSQL 16; `57/57` backend tests passing (including live PostgreSQL 16 Admin/Farmer/Crop concurrency checks); clean `tsc --noEmit` & Vite production build; live Chromium E2E across Admin, Farmer, Buyer, and Transporter workspaces at desktop & `375px` mobile.

---

### Phase 11+: Mandi Price Intelligence, AI Assistant & Production Packaging (Upcoming)
- **Goals:** Market intelligence analytics & alerts (Module 10), Kisan Sahayak grounded Gemini assistant (Module 11), PWA offline/service-worker setup, and Capacitor Android APK packaging / deployment readiness.
