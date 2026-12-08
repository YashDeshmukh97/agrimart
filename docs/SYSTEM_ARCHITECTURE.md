# Agrimart — System Architecture & Engineering Design

**Version:** 1.1 (Agrimart brand identity; legacy `mandimitra` DB/API identifiers preserved for compatibility)

**Target Deliverables:** Responsive Web App (PWA) + Android APK (Capacitor) + FastAPI Backend + PostgreSQL Database

---

## 1. High-Level System Architecture

Agrimart follows a decoupled **Client–API–Database** architecture. A single **React + TypeScript + Vite** codebase serves both the responsive web application (with PWA support) and the native **Android APK** via **Capacitor** WebView wrapping.

```mermaid
flowchart TB
    subgraph Clients["Client Layer (Single React + Vite Codebase)"]
        WEB["Web Browser / PWA<br/>(Desktop & Mobile Responsive)"]
        APK["Android APK<br/>(Capacitor WebView + Native Plugins)"]
    end

    subgraph FrontendStack["Frontend Modules"]
        UI["React 18 + TypeScript + Tailwind CSS"]
        ROUTER["React Router v6 + Role Guards"]
        CHARTS["Recharts (Mandi Price Trends)"]
        MAP["Leaflet + OpenStreetMap (Farm & Mandi Maps)"]
        I18N["i18n Engine (English / Hindi / Marathi)"]
    end

    subgraph Backend["Backend Layer (Python + FastAPI)"]
        API["FastAPI REST API (/api/v1)"]
        AUTH["JWT Auth & RBAC Middleware"]
        SERVICES["Domain Services<br/>(Crops, Pools, Bids, Orders, Mandis, Admin, Notifications)"]
        AI_SVC["Kisan Sahayak AI Service<br/>(Tool-Calling Orchestrator)"]
    end

    subgraph DataAndExternal["Persistence & External Services"]
        PG[("PostgreSQL Database<br/>(SQLAlchemy 2.0 + Alembic)")]
        GEMINI["Google Gemini API<br/>(google-genai SDK / gemini-4-hydrogen)"]
        OSM["OpenStreetMap Tile Server"]
    end

    WEB --> FrontendStack
    APK --> FrontendStack
    FrontendStack -->|"HTTPS JSON + Bearer JWT"| API
    API --> AUTH --> SERVICES
    API --> AUTH --> AI_SVC
    SERVICES --> PG
    AI_SVC -->|"Grounding DB Queries (Prices, Buyers, Crops, Orders)"| SERVICES
    AI_SVC -->|"Function Calling / Interactions"| GEMINI
    MAP -->|"Map Tiles"| OSM
```

---

## 2. Frontend Architecture

### 2.1 Core Stack
- **Framework:** React 18 + TypeScript + Vite (`frontend/`)
- **Styling:** Tailwind CSS configured with Agrimart semantic theme tokens:
  - Forest Green (`#1B4332` / `#143326`)
  - Leaf Green (`#2D6A4F` / `#40916C`)
  - Off White (`#F8F9F4` / `#FAFAF5`)
  - Harvest Gold (`#D97706` / `#E9C46A`)
- **Routing:** `react-router-dom` with:
  - `PublicOnlyRoute` (redirects authenticated users to role dashboard)
  - `ProtectedRoute` (verifies valid JWT session)
  - `RoleGuard` (enforces `farmer`, `buyer`, `transporter`, or `admin` access)
- **Data Visualization:** `recharts` for responsive mandi price trend lines, area bands (min/modal/max), and regional price comparisons.
- **Mapping:** `leaflet` + `react-leaflet` for interactive farm/mandi pin selection and marketplace geographic browsing.
- **Multilingual Support (i18n):** Lightweight typed dictionary/i18next system supporting **English (`en`)**, **Hindi (`hi`)**, and **Marathi (`mr`)**, persisted per user profile and in `localStorage`.
- **PWA Support:** `vite-plugin-pwa` generating a web manifest and Workbox service worker caching app shell assets and static fonts for low-bandwidth rural resilience (API mutations remain online-first with clear offline state banners).

### 2.2 State & API Client Strategy
- **AuthContext:** Holds authenticated user object, access/refresh token lifecycle, login/logout methods, and automatic silent token refresh on `401`.
- **LanguageContext:** Active locale (`en` | `hi` | `mr`) synchronized with `user.preferred_language`.
- **Typed API Client (`src/api/client.ts`):** Centralized `fetch`/Axios wrapper injecting `Authorization: Bearer <token>`, normalizing backend error payloads, and enforcing request timeouts.

---

## 3. Backend Architecture

### 3.1 Core Stack
- **Framework:** Python 3.11+ with **FastAPI** and **Uvicorn**.
- **ORM & Migrations:** **SQLAlchemy 2.0** (declarative typed models) + **Alembic** schema migrations.
- **Database:** **PostgreSQL 15+** using `psycopg` (v3) driver.
- **Validation:** **Pydantic v2** request/response schemas and `pydantic-settings` for `.env` configuration.
- **Security:**
  - Password hashing via `passlib[bcrypt]` or `argon2-cffi`.
  - JWT signing (`HS256`) via `PyJWT` or `python-jose` with short-lived access tokens (`30 min`) and refresh tokens (`7 days`).
  - Strict dependency injection (`get_current_active_user`, `require_role([UserRole.FARMER])`, etc.) plus resource-ownership checks in services.

### 3.2 Layered Backend Design
1. **Routers (`app/api/v1/`):** HTTP parsing, query parameters, OpenAPI metadata, dependency injection of auth & DB session.
2. **Schemas (`app/schemas/`):** Input validation (e.g., positive quantities, valid phone regex, valid date ranges) and strict output serialization.
3. **Services (`app/services/`):** Transactional business logic (e.g., atomic bid acceptance creating an order and decrementing crop quantity; pool locking and share percentage recalculation; notification dispatching).
4. **Models (`app/models/`):** SQLAlchemy ORM entities with constraints and indexes.

---

## 4. Kisan Sahayak AI Architecture (Grounded Gemini Integration)

To guarantee that Kisan Sahayak **never hallucinates live mandi prices or buyer availability**, the backend implements a **Tool-Grounded AI Orchestration Pipeline** using the official **`google-genai` SDK (>= 3.2.0)** and **`gemini-4-hydrogen`**.

```mermaid
sequenceDiagram
    actor User as Farmer / Buyer
    participant UI as Kisan Sahayak Chat UI
    participant API as POST /api/v1/ai/chat
    participant AI as Gemini 4 Hydrogen (google-genai)
    participant DB as PostgreSQL (via Backend Services)

    User->>UI: "पुणे मंडी में प्याज का भाव क्या है?" (Marathi/Hindi/English)
    UI->>API: { session_id, message, language }
    API->>AI: Send prompt + system instructions + tool declarations
    AI-->>API: Tool Call: get_mandi_prices(crop="onion", district="Pune")
    API->>DB: Query mandi_prices JOIN mandis
    DB-->>API: Rows [{ mandi, min, modal, max, date, is_demo }]
    API-->>AI: Return grounded tool result JSON
    AI-->>API: Final response in user's language citing exact DB values (+ DEMO DATA note if is_demo=true)
    API->>DB: Persist chat_messages (with tool_calls_used & data_sources)
    API-->>UI: { reply, data_sources, contains_demo_data }
```

### Grounding Tools Exposed to Gemini
1. `query_mandi_prices(crop_name, state?, district?, days?)` — Fetches actual `mandi_prices` records joined with `mandis`.
2. `query_marketplace_listings(crop_name?, state?, district?, max_price?)` — Fetches active `crop_listings`.
3. `query_buyer_demand(crop_name?, district?)` — Summarizes active `buyer_profiles` categories and open buyer `bids` demand without exposing private PII.
4. `query_group_pools(crop_name?, state?, status?)` — Fetches active `group_pools` looking for members or buyers.
5. `query_my_account_summary()` — Scoped strictly to `current_user.id` for their own listings, bids, and orders.

**Guardrails:**
- System instruction explicitly forbids inventing prices, mandis, or buyer counts; if a tool returns `[]`, the model must report that no matching records exist in Agrimart's database.
- Every assistant response stores `tool_calls_used`, `data_sources`, and `contains_demo_data` in `chat_messages` so the UI displays a verifiable source chip (and `DEMO DATA` badge when applicable).

---

## 5. Planned Repository Folder Structure

```text
agritech/
├── docs/
│   ├── PROJECT_REQUIREMENTS.md
│   ├── SYSTEM_ARCHITECTURE.md
│   ├── DATABASE_SCHEMA.md
│   ├── API_DOCUMENTATION.md
│   ├── DEVELOPMENT_ROADMAP.md
│   └── DEPLOYMENT_AND_APK.md          # Added in Phase 11
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts                 # Vite + PWA plugin config
│   ├── tailwind.config.js             # Forest/Leaf/OffWhite/Gold palette
│   ├── capacitor.config.ts            # Capacitor Android wrapper config
│   ├── .env.example
│   ├── public/
│   │   ├── icons/                     # PWA & Capacitor launcher assets
│   │   └── manifest.webmanifest
│   ├── android/                       # Generated by `npx cap add android` (Phase 11)
│   └── src/
│       ├── main.tsx
│       ├── App.tsx
│       ├── index.css
│       ├── api/                       # Typed REST modules (auth, crops, pools, bids, orders, mandis, ai, admin, notifications)
│       ├── components/
│       │   ├── ui/                    # Reusable primitives (Button, Card, Input, Select, Modal, Badge, Spinner, EmptyState, ErrorState)
│       │   ├── layout/                # AppShell, TopNav, MobileBottomNav, Sidebar, ProtectedRoute, RoleGuard
│       │   ├── maps/                  # LeafletMapView, LocationPickerModal
│       │   ├── charts/                # MandiPriceTrendChart, MandiComparisonBarChart
│       │   ├── ai/                    # FloatingAssistantDrawer, SourceAttributionChip
│       │   ├── payments/              # OrderPaymentPanel
│       │   └── logistics/             # OrderDeliveryPanel
│       ├── context/                   # AuthContext, LanguageContext, ToastContext
│       ├── i18n/                      # en.ts, hi.ts, mr.ts, index.ts
│       ├── pages/
│       │   ├── LandingPage.tsx
│       │   ├── auth/                  # LoginPage.tsx, RegisterPage.tsx
│       │   ├── farmer/                # FarmerDashboardPage.tsx, CropManagementPage.tsx
│       │   ├── buyer/                 # BuyerDashboardPage.tsx
│       │   ├── marketplace/           # MarketplacePage.tsx, ListingDetailPage.tsx
│       │   ├── pools/                 # GroupPoolsPage.tsx, PoolDetailPage.tsx
│       │   ├── bids/                  # BidsPage.tsx
│       │   ├── orders/                # OrdersPage.tsx, OrderDetailPage.tsx
│       │   ├── intelligence/          # MarketIntelligencePage.tsx
│       │   ├── assistant/             # KisanSahayakPage.tsx
│       │   ├── admin/                 # AdminDashboardPage.tsx, AdminLogisticsPage.tsx
│       │   ├── transporter/           # TransporterDashboardPage.tsx
│       │   ├── notifications/         # NotificationsPage.tsx
│       │   └── profile/               # ProfilePage.tsx
│       ├── types/                     # Shared TypeScript interfaces matching API schemas
│       └── utils/                     # Formatters (INR, dates, units), validation helpers
└── backend/
    ├── pyproject.toml / requirements.txt
    ├── alembic.ini
    ├── .env.example
    ├── alembic/
    │   └── versions/
    ├── app/
    │   ├── main.py                    # FastAPI app factory, CORS, lifespan, exception handlers
    │   ├── core/
    │   │   ├── config.py              # Pydantic BaseSettings (.env, JWT, Payment Test Mode guards)
    │   │   ├── database.py            # SQLAlchemy engine & SessionLocal dependency
    │   │   ├── security.py            # JWT creation/verification, Argon2id password hashing
    │   │   ├── security_middleware.py # HTTP security headers, X-Request-ID, payload cap, rate limiting
    │   │   └── exceptions.py          # Custom domain HTTP exceptions
    │   ├── models/                    # SQLAlchemy ORM models (user, crop, pool, bid, order, payment, logistics, mandi, chat, notification, audit)
    │   ├── schemas/                   # Pydantic v2 request/response DTOs
    │   ├── services/                  # Business logic (admin_service, audit_service, payment_service, logistics_service, payment_providers)
    │   ├── api/
    │   │   ├── deps.py                # get_db, get_current_user, require_roles
    │   │   └── v1/                    # Modular FastAPI routers (admin, orders, payments, deliveries, farmer_deliveries, transporter_deliveries, admin_logistics, webhooks)
    │   └── seed/
    │       └── demo_data.py           # Idempotent seeder marking sample data is_demo=True
    └── tests/                         # Pytest + FastAPI TestClient suites per module
```

---

## 6. Packaging the Same React Web App into an Android APK (Capacitor)

Agrimart uses **Capacitor (`@capacitor/core`, `@capacitor/cli`, `@capacitor/android`)** so the **exact same compiled React web bundle (`frontend/dist`)** runs inside an Android native WebView shell without rewriting UI code in React Native.

### 6.1 Integration Architecture
1. **Single Build Output:** Running `npm run build` inside `frontend/` compiles TypeScript, Tailwind CSS, and React into `frontend/dist/`.
2. **Capacitor Configuration (`frontend/capacitor.config.ts` — planned Phase 12):**
   - `appId`: `"com.agrimart.app"` *(historical Phase 0 architecture drafts referenced `com.mandimitra.app`; no Capacitor config or APK exists yet prior to Phase 12, so changing the planned `appId` carries zero active compatibility impact)*
   - `appName`: `"Agrimart"`
   - `webDir`: `"dist"`
   - `server.androidScheme`: `"https"` (ensures secure context for WebView storage, geolocation, and PWA/service-worker compatibility).
3. **Syncing Web Assets to Android:**
   - `npx cap sync android` copies `frontend/dist/` into `frontend/android/app/src/main/assets/public/` and updates native Capacitor plugin bridges.
4. **Progressive Native Enhancements (Web-Safe Fallbacks):**
   - **Geolocation:** Use `@capacitor/geolocation` when `Capacitor.isNativePlatform()` is true, falling back to browser `navigator.geolocation` on web.
   - **Android Back Button:** Register `@capacitor/app` `backButton` listener to pop React Router history instead of immediately closing the app.
   - **Status Bar & Safe Areas:** Apply `@capacitor/status-bar` styling (Forest Green `#1B4332`) and CSS `env(safe-area-inset-top/bottom)` padding so mobile navigation never collides with Android system bars.
   - **Network Status:** `@capacitor/network` listener to display an instant offline banner in rural low-signal zones.
5. **Networking, CORS & Cleartext Rules:**
   - **Production APK:** Points `VITE_API_BASE_URL` to the HTTPS deployed FastAPI domain (e.g., `https://api.agrimart.example.com/api/v1`).
   - **Local Emulator Testing:** Points to `http://10.0.2.2:8000/api/v1` (Android emulator host loopback) with `android:usesCleartextTraffic="true"` enabled **only** in debug builds (`src/debug/AndroidManifest.xml`), never in release builds.
   - **Backend CORS:** FastAPI `CORSMiddleware` must allow `https://localhost` and `capacitor://localhost` alongside the web frontend origin.
6. **APK Generation Pipeline:**
   - Debug APK: `cd frontend/android && ./gradlew assembleDebug` -> `app/build/outputs/apk/debug/app-debug.apk`.
   - Release APK: Configure `keystore.properties` (excluded from git) and run `./gradlew assembleRelease` -> signed `app-release.apk`.

---

## 7. Risks, Dependencies & External API Requirements

### 7.1 Workspace Environment Findings (Inspected at Phase 0)
During Phase 0 workspace inspection (`c:\Users\Yash Deshmukh\OneDrive\Desktop\agritech`), the directory was empty and the following local toolchain status was observed:
- **Available:** Node.js `v24.21.0`, npm `11.19.0`, Git, Docker CLI, Java `26.0.2.1`.
- **Missing on PATH (Prerequisites before respective phases):**
  - **Python 3.11+ & pip/uv** (required before Phase 2 backend implementation).
  - **PostgreSQL** (`psql` not on PATH; can be installed locally or run cleanly via Docker `postgres:16` container).
  - **Android SDK, Gradle & JDK 17/21** (required before Phase 11 APK build; note that Java 26 is installed on PATH, which may cause compatibility issues with Android Gradle Plugin—installing Android Studio's bundled JDK 17/21 or setting `JAVA_HOME` specifically for Android builds is recommended).

### 7.2 External APIs & Keys Required
| Dependency | Purpose | Credential / Env Var | Notes |
| :--- | :--- | :--- | :--- |
| **Google Gemini API** | Kisan Sahayak multilingual chatbot (`gemini-4-hydrogen` via `google-genai`) | `GEMINI_API_KEY` (backend `.env` only) | Never expose key to frontend. Requires rate limiting and graceful fallback message if quota/network fails. |
| **OpenStreetMap (OSM)** | Leaflet map tiles for Marketplace & Mandi Map | None (public tiles) | Comply with OSM Tile Usage Policy; add proper attribution and consider tile caching/fallback if offline. |
| **PostgreSQL** | Primary relational database | `DATABASE_URL` (backend `.env`) | Local Postgres or Docker Compose service. |
| **Agmarknet / Data.gov.in** *(Optional)* | Live government mandi price feeds | `DATA_GOV_API_KEY` (optional) | Core system uses PostgreSQL `mandi_prices` managed by Admin + clearly labeled `DEMO DATA` seed; external sync adapter can be plugged in without schema changes. |
| **Razorpay Payment Gateway (Test Mode)** | Buyer checkout, server payment verification, webhooks & refunds | `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` (backend `.env` only; `PAYMENT_MODE=test` default) | Provider-abstracted in `services/payment_providers/`. Only public `gateway_key_id` is returned to Checkout; secrets never enter JS/logs. |

### 7.3 Key Technical & Product Risks + Mitigations
1. **AI Price Hallucination Risk:** Gemini inventing mandi prices or buyer names.
   - *Mitigation:* Enforce mandatory backend tool calling + strict system prompt + post-check verifying tool usage before returning price/buyer claims.
2. **Android Gradle / JDK Version Mismatch:** Java 26 on host may fail Android Gradle Plugin builds.
   - *Mitigation:* Pin `org.gradle.java.home` or `JAVA_HOME` to Android Studio JBR (JDK 17/21) during Phase 11.
3. **Capacitor CORS / Mixed Content Failure:** WebView blocking HTTP API requests from `https://localhost`.
   - *Mitigation:* Explicitly include Capacitor origins in FastAPI `CORS_ORIGINS`, use HTTPS in production, and restrict cleartext config to Android `debug` manifest only.
4. **Concurrency in Bidding, Group Pools, Payments & Logistics:** Two buyers accepting/bidding simultaneously on remaining crop quantity, duplicate delivery attempts for an order, or overlapping transporter assignments.
   - *Mitigation:* Wrap bid acceptance, pool joining, payment processing, and delivery transitions in PostgreSQL row-level locking (`SELECT ... FOR UPDATE` in canonical order `orders -> deliveries -> transporter_profiles`) plus partial unique indexes (`uq_deliveries_single_active_per_order`, `uq_payments_single_primary_capture_per_order`).
5. **Delivery Proof Storage Boundary (Phase 9):** Dedicated object/multipart file storage for binary images/PDFs is not yet configured in the backend.
   - *Mitigation:* Persist validated reference codes (`reference_code`) and path-traversal/XSS-sanitized `storage_reference` pointers in `delivery_proofs` without unauthenticated file writes.
6. **Admin Control Center Security, Single-Process Rate Limiting & Row Locking (Phase 10 / 10.2):**
   - *Mitigation:* All admin mutations (`update_user_account_status`, `moderate_farmer_verification`, `moderate_crop_listing`, `initiate_admin_refund`) acquire PostgreSQL row locks without outer-join `FOR UPDATE` conflicts, preserve append-only sanitized `admin_audit_logs` with `request_id`/`outcome`, and protect CSV exports against formula injection (`=`, `+`, `-`, `@`).
   - *Rate Limiter Limitations & Production Scaling (Phase 10.2):* `SecurityHardeningMiddleware` uses an in-memory per-process `threading.Lock` + `deque` sliding window on `auth`, `payments`, and `admin_export`. Under multi-worker (`--workers N > 1`) or multi-container production deployments, workers maintain isolated buckets (`N × limit` effective throughput) and idle IP keys remain in memory until process restart. Furthermore, behind reverse proxies/load balancers without explicit trusted-proxy CIDR validation (`ProxyHeadersMiddleware`), `request.client.host` resolves to the proxy IP rather than the client IP. Multi-worker production scaling therefore requires migrating to an atomic **Redis-backed shared store** (Lua/`ZSET` sliding window with bounded `PEXPIRE` TTLs) and trusted proxy `X-Forwarded-For` extraction.
7. **Rural Low-Bandwidth & Multilingual UX:** Slow image loads or confusing English-only jargon.
   - *Mitigation:* PWA asset caching, compressed image uploads/thumbnails, clean Hindi/Marathi/English translations (`Noto Sans Devanagari`), and high-contrast visual status badges.
