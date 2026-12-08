# Agrimart — Project Requirements Specification

**Version:** 1.1 (Rebranded from MandiMitra to Agrimart pre-commit)

**Project Name:** Agrimart *(formerly MandiMitra during Phases 0–11.9.1)*

**Project Type:** AI-powered Agricultural Market Access Web Application (Progressive Web App + Android APK via Capacitor)  
**Important Platform Note:** Agrimart is a **React + TypeScript + Vite Web Application** packaged for Android using **Capacitor**—it is **NOT** a React Native application.

---

## 1. Executive Summary

Agrimart empowers Indian farmers, farmer collectives, and agricultural buyers with transparent market access, direct and collective selling, structured bidding/negotiation, real-time and historical mandi price intelligence, and a multilingual AI assistant (**Kisan Sahayak**) supporting **Hindi, Marathi, and English**.

The platform is engineered with a mobile-first, accessible design tailored for rural usability while delivering full desktop responsiveness for wholesale buyers and platform administrators.

---

## 2. Target User Roles & Access Matrix

| Role | Code | Primary Responsibilities | Restrictions |
| :--- | :--- | :--- | :--- |
| **Farmer** | `farmer` | Manage crop listings, join/create group selling pools, review/counter/accept/reject buyer bids, fulfill orders, inspect mandi price trends, chat with Kisan Sahayak, manage profile & alerts. | Cannot place bids on listings, cannot access admin moderation or system-wide user management. |
| **Buyer** | `buyer` | Browse marketplace & group pools, place bids & counter-offers, place direct orders, track order delivery, compare mandi prices, chat with Kisan Sahayak, manage profile & alerts. | Cannot create farmer crop listings or join farmer group selling pools, cannot access admin moderation. |
| **Admin** | `admin` | Verify farmer/buyer accounts, moderate crop listings, manage mandi directory & mandi price records, resolve order disputes, view platform analytics & audit logs. | Admin role cannot be self-assigned via public registration; seeded/promoted securely via backend CLI/seed script. |

---

## 3. Core Modules & Functional Requirements

### Module 1: Landing Page (`/`)
- Publicly accessible overview of Agrimart's value proposition for farmers and buyers.
- Multilingual switcher (**English / हिन्दी / मराठी**) available immediately on landing.
- Showcase of sample mandi price highlights and featured crops—**explicitly badged `DEMO DATA`** whenever seeded/sample records are shown.
- Clear role-based onboarding CTAs (*"Join as Farmer"*, *"Join as Buyer"*, *"Sign In"*).
- PWA install prompt banner when supported by the browser.

### Module 2: Authentication (`/login`, `/register`)
- Registration with full name, phone number (10-digit Indian mobile validation), optional email, password (min 8 chars, complexity rules), role selection (`farmer` or `buyer`), state/district, and preferred language (`en`, `hi`, `mr`).
- Login via phone number or email + password.
- JWT-based stateless authentication (short-lived Access Token + Refresh Token rotation/validation).
- Role-aware post-login redirect (`/farmer/dashboard`, `/buyer/dashboard`, `/admin/dashboard`).
- Protected route guards enforcing authentication and role authorization.

### Module 3: Farmer Dashboard (`/farmer/dashboard`)
- Summary KPI cards: Active Crop Listings, Open Incoming Bids, Active Group Pools, Pending/In-Transit Orders, Total Completed Sales Value.
- Quick action buttons: *Add New Crop*, *Join Group Pool*, *Check Mandi Prices*, *Ask Kisan Sahayak*.
- Recent incoming bids requiring action (Accept / Counter / Reject).
- Local mandi price snapshot matching the farmer's district/crops.

### Module 4: Buyer Dashboard (`/buyer/dashboard`)
- Summary KPI cards: Active Bids Placed, Counter-Offers Awaiting Response, Active Orders, Total Procurement Volume.
- Quick sourcing shortcuts by crop category and region.
- Interactive regional supply summary (Leaflet map link / preview).
- Recent bid and order status timeline.

### Module 5: Crop Management (`/farmer/crops`)
- Full CRUD for farmer crop listings:
  - Crop name, category (Grains, Pulses, Vegetables, Fruits, Oilseeds, Spices, Cash Crops), variety.
  - Quantity & unit (`kg`, `quintal`, `ton`), minimum expected price per unit (`INR`).
  - Quality grade (`A`, `B`, `C`, `organic`), harvest date, availability expiry date, description.
  - Farm location (state, district, coordinates via Leaflet pin selector or GPS).
  - Image attachment support (validated upload/URL with fallback placeholder).
- Lifecycle status management: `draft`, `active`, `in_pool`, `reserved`, `sold`, `expired`, `archived`.
- Prevents deletion of listings tied to active bids or orders (enforces archival/status guards).

### Module 6: Agricultural Marketplace (`/marketplace`, `/marketplace/:id`)
- Unified browse and search for individual crop listings and active group selling pools.
- Filters: keyword search, crop category, state/district, quality grade, price range, quantity range, sorting (newest, lowest price, highest quantity).
- Dual view toggle: **Grid/List View** and **Interactive Leaflet Map View** showing approximate farm/mandi locations with price popups.
- Listing Detail View: full crop specs, farmer verification badge, price benchmark comparison against nearby mandi modal price, actions for Buyers (*Place Bid*, *Direct Order*) and visibility rules.

### Module 7: Group Selling (`/pools`, `/pools/:id`)
- Enables small/marginal farmers to aggregate produce into a collective `GroupPool` to attract bulk buyers and better pricing.
- Create Pool: target crop, variety, quality standard, target aggregate quantity, minimum target price per unit, target mandi/district, closing deadline.
- Join Pool: farmers contribute quantity from an existing crop listing (or standalone commitment) with automatic calculation of pool progress (`current_quantity / target_quantity`) and member share percentage.
- Pool Lifecycle: `open` -> `locked` (target met or creator locks for bidding) -> `bidding` -> `sold` -> `cancelled`.
- Collective order distribution view showing each farmer's proportional quantity and payout share.

### Module 8: Bidding and Negotiation (`/bids`)
- Structured negotiation workflow on both individual `CropListing` and `GroupPool` targets.
- Buyer initiates a bid with requested quantity, offered price per unit, and optional delivery/terms note.
- Farmer (or Pool Creator) can **Accept**, **Reject**, or **Counter-Offer** with a revised price/quantity and note.
- Buyer can respond to counter-offers (**Accept Counter**, **Re-Counter**, or **Withdraw**).
- Complete immutable `BidNegotiation` audit trail visible to both parties.
- Accepting a bid automatically transitions the bid to `accepted`, reserves/updates listing or pool availability, and creates a linked `Order`.

### Module 9: Order Management (`/orders`, `/orders/:id`)
- Supports orders created via **Direct Buy** (at or above minimum listing price) or **Accepted Bid**.
- Captures agreed quantity, unit price, total amount, pickup/delivery address, logistics notes, and status progression:
  - `pending_confirmation` -> `confirmed` -> `packed` -> `in_transit` -> `delivered` -> `completed` (plus `cancelled` / `disputed`).
- Role-specific permitted state transitions enforced on the backend.
- Order detail page with itemized summary, participant contact/location metadata, status timeline, and dispute reporting button for Admin review.

### Module 10: Mandi Price Intelligence (`/market-intelligence`)
- Filterable mandi price explorer by crop, state, district, mandi, and date range.
- **Recharts** visualizations:
  - Min / Modal / Max price trend line & area charts (7-day, 30-day, 90-day).
  - Cross-mandi price comparison bar chart.
- **Leaflet** interactive mandi map displaying registered mandis with latest modal prices.
- **Price Alerts**: users can configure alerts when a crop's modal price crosses above or below a target threshold.
- Transparent data provenance badge: seeded market datasets are explicitly tagged `is_demo = true` and rendered with a visible **`DEMO DATA`** badge.

### Module 11: Kisan Sahayak AI Chatbot (`/assistant` + floating quick-access drawer)
- Conversational AI assistant supporting **Hindi (`hi`)**, **Marathi (`mr`)**, and **English (`en`)** with language selector and automatic script/language matching.
- Answers:
  - General farming & agronomy questions (crop care, soil, seasonal practices).
  - Crop-specific post-harvest grading and storage guidance.
  - Agricultural market & Agrimart platform usage guidance.
  - Live/stored **Mandi price queries** retrieved directly from PostgreSQL via backend tools.
  - **Buyer demand & marketplace availability queries** retrieved directly from PostgreSQL via backend tools.
  - User-specific context (farmer's active listings, pending bids, or buyer's orders) scoped strictly to the authenticated user.
- **Strict Grounding Policy:**
  - Kisan Sahayak **MUST** retrieve actual application data via backend API/tool calls before answering any query about mandi prices, buyer availability, or user listings/orders.
  - **NEVER** fabricate or guess live mandi prices or buyer availability. If no matching database record exists, it must clearly state that data is currently unavailable for that crop/mandi.
  - If retrieved records carry `is_demo = true`, the assistant must transparently note that the figures are **DEMO DATA**.

### Module 12: Admin Dashboard (`/admin/dashboard`)
- Platform-wide KPIs: Total Users (Farmers/Buyers), Verified Accounts, Active Listings, Active Group Pools, Total Orders & GMV, Disputed Orders.
- User Management & Verification: review KYC metadata, approve/reject verification (`verified` / `rejected`), suspend/reactivate accounts.
- Listing Moderation: review flagged or newly posted listings, deactivate policy-violating listings.
- Mandi & Price Data Management: add/update mandis and publish/import mandi price records (with `is_demo` flag control).
- Dispute Resolution: inspect disputed orders and resolve to `completed` or `cancelled`.
- Immutable Admin Audit Log viewer.

### Module 13: Notifications (`/notifications` + navbar popover)
- Real-time polling / refreshable notification center triggered by key domain events:
  - New bid received, counter-offer received, bid accepted/rejected/withdrawn.
  - Group pool member joined, pool locked/target reached.
  - Order status updated or disputed.
  - Price alert threshold triggered.
  - Account verification status updated.
- Unread badge counter in top navigation bar, individual mark-as-read, and mark-all-as-read.

### Module 14: User Profile (`/profile`)
- View and edit personal/business details, preferred language (`en`, `hi`, `mr`), location (state, district, village/city, interactive Leaflet coordinate picker).
- Role-specific sub-profile fields:
  - Farmer: farm size (acres), primary crops, FPO membership name, UPI ID / masked payout details, verification document reference.
  - Buyer: business name, business type, GST/trade license reference, preferred procurement categories.
- Account security: change password with current password verification.

---

## 4. Design & Accessibility Requirements

| Dimension | Requirement |
| :--- | :--- |
| **Color Palette** | **Forest Green** (`#1B4332` primary, `#143326` deep), **Leaf Green** (`#2D6A4F` / `#40916C` interactive accents), **Off White** (`#F8F9F4` / `#FAFAF5` surfaces), **Harvest Gold** (`#D97706` / `#E9C46A` highlights, badges, CTAs). |
| **Typography** | Clean geometric sans-serif (`Inter` / `Plus Jakarta Sans`) paired with `Noto Sans Devanagari` for crisp Hindi and Marathi rendering. |
| **Mobile-First & Rural UX** | Minimum `44x44px` tap targets, bottom navigation bar on mobile viewports, high-contrast labels, clear status badges, concise copy with icons, zero horizontal overflow. |
| **Feedback States** | Every async view must implement explicit **Loading** (skeleton/spinner), **Empty** (actionable guidance), and **Error** (retryable message) states. |
| **No Fake UI** | Every visible button, link, tab, and filter must map to real implemented functionality—zero dead controls or placeholder stubs. |

---

## 5. Non-Functional & Engineering Rules

1. **Frontend / Backend Separation:** Independent `frontend/` and `backend/` applications communicating strictly over RESTful JSON APIs.
2. **Reusable Components:** Shared UI primitives (`Button`, `Card`, `Badge`, `Modal`, `DataTable`, `EmptyState`, `ErrorBanner`, `MapPicker`, `LanguageSwitcher`) under `frontend/src/components/ui/`.
3. **Database Integrity:** Normalized PostgreSQL schema with foreign keys, check constraints, unique constraints, and UTC timestamps.
4. **Secure RBAC:** JWT validation + role dependency guards on every non-public API route; resource ownership checks (e.g., farmer can edit only their own crops).
5. **Secrets Management:** All credentials (`DATABASE_URL`, `JWT_SECRET_KEY`, `GEMINI_API_KEY`) loaded exclusively from environment variables (`.env`, gitignored, accompanied by `.env.example`).
6. **Validation:** Client-side form validation + strict server-side Pydantic v2 schema validation.
7. **Demo Data Transparency:** Sample/seeded market data and demo listings marked `is_demo = true` in DB and visibly badged `DEMO DATA` in the UI.
8. **Testing & Documentation:** Every phase includes automated backend pytest/API verification, frontend TypeScript/build checks, and continuous doc updates.
