# MandiMitra — Phase 1.1 Quality Assurance Report

**Date:** 2026-12-04  
**Scope:** Phase 1 Frontend QA Pass (`http://localhost:5173/`)  
**Phase 0 Docs Status:** Preserved unmodified  
**Backend Status:** Not started (strictly Phase 1.1 frontend verification)

---

## 1. Routes Tested (All 22 Routes)

All 22 planned application routes (3 Public + 9 Farmer + 5 Buyer + 5 Admin) were launched in a live headless browser against the Vite development server and visually/functionally verified:

| Group | Route | Status | Notes |
| :--- | :--- | :--- | :--- |
| **Public** | `/` | Pass | Landing page, hero, workflow, benefits, `DEMO DATA` marketplace preview, Recharts trend chart, language switcher, footer |
| **Public** | `/login` | Pass | Validation errors on empty submit; honest Phase 2/3 backend-pending toast on valid submit |
| **Public** | `/register` | Pass | Farmer/Buyer role toggle, field validation, honest Phase 2/3 backend-pending toast |
| **Farmer** | `/farmer/dashboard` | Pass | 4 KPI StatCards (`DEMO DATA`), quick links, Recharts trend chart, Group Selling progress, Bids table & modal |
| **Farmer** | `/farmer/crops` | Pass | SearchBar, FilterPanel, sample crop table, Inspect modal |
| **Farmer** | `/farmer/crops/add` | Pass | Validated form + local Listing Preview modal; single active sidebar link verified |
| **Farmer** | `/farmer/marketplace` | Pass | SearchBar, Category/Grade FilterPanel, responsive cards, View Details modal |
| **Farmer** | `/farmer/group-selling` | Pass | Pool search/status filter, progress bars, Inspect Pool modal |
| **Farmer** | `/farmer/orders` | Pass | Order search/status filter, horizontal-scroll table, Order Timeline modal |
| **Farmer** | `/farmer/prices` | Pass | Dual Recharts charts (`MandiPriceTrendChart`, `MandiComparisonBarChart`), filters, daily price table |
| **Farmer** | `/farmer/assistant` | Pass | `en`/`hi`/`mr` language toggle, sample prompt chips, honest Phase 9 grounding reply |
| **Farmer** | `/farmer/profile` | Pass | Profile validation + language sync + Phase 3 backend-pending toast |
| **Buyer** | `/buyer/dashboard` | Pass | 4 KPI StatCards (`DEMO DATA`), Mandi Comparison chart, featured lots, orders table |
| **Buyer** | `/buyer/marketplace` | Pass | Search (`"Wheat"`), Category/Grade filters, Reset, View Details modal |
| **Buyer** | `/buyer/bids` | Pass | Bid search/status filter, Inspect Thread modal |
| **Buyer** | `/buyer/orders` | Pass | Order search/status filter, Order Timeline modal |
| **Buyer** | `/buyer/profile` | Pass | Profile validation + language sync + Phase 3 backend-pending toast |
| **Admin** | `/admin/dashboard` | Pass | 4 KPI StatCards (`DEMO DATA`), Monthly Order Volume bar chart, Verification Queue table |
| **Admin** | `/admin/users` | Pass | Search, Role & KYC filters, Inspect user modal |
| **Admin** | `/admin/listings` | Pass | Search, Category filter, moderation ledger |
| **Admin** | `/admin/orders` | Pass | Search, Order status filter (including `Disputed`), Admin Review modal |
| **Admin** | `/admin/analytics` | Pass | Monthly GMV line chart + Mandi trend & comparison charts |

### Responsive Viewports & Console Check
- **Desktop (`1280x800`):** 0 horizontal overflow, all layouts & charts responsive.
- **Tablet (`768x1024`):** Verified `/` + 5 core workspace routes (`/farmer/dashboard`, `/farmer/crops`, `/farmer/prices`, `/buyer/marketplace`, `/admin/dashboard`) — 0 horizontal overflow after header fix; mobile/tablet menus open and close cleanly.
- **Mobile (`375x812`):** 0 horizontal overflow; public hamburger menu and dashboard sidebar drawer open, display all links, and close cleanly; Recharts scale inside containers (`287x288`).
- **Console & Page Errors:** **0 `console.error`** and **0 uncaught page errors** across initial and re-verified routes.

---

## 2. Visual & UI Issues Found During QA

1. **[Medium] Tablet (`768x1024`) Horizontal Header Overflow on All Routes**
   - *Cause:* `Navbar.tsx` rendered full desktop links (`md:flex`) and full `LanguageSwitcher` + `Sign In` / `Join Platform` buttons (on public pages) or `Demo Views:` workspace pills + `LanguageSwitcher` (on workspace pages) in a single non-wrapping row at `768px`, pushing elements past `768px` (up to `839px` on `/` and clipping `"मराठी"` on workspace pages).
2. **[Medium] 4th KPI Card Icon Box Overflow on Desktop (`1280x800`)**
   - *Cause:* On `/farmer/dashboard` (*"Sample Orders Value ₹4,43,200"*) and `/admin/dashboard` (*"Sample GMV Volume ₹4,43,200"*), `StatCard.tsx` used `text-2xl sm:text-3xl` without `min-w-0 flex-1` on the text container, pushing the right-hand icon box `2px` past the card's right edge (`right=1235` vs card `right=1233`).
3. **[Low] Dual Active Sidebar Link Highlighting on `/farmer/crops/add`**
   - *Cause:* `Sidebar.tsx` rendered `<NavLink>` without the `end` prop, causing `/farmer/crops` (`My Crops`) to remain highlighted alongside `/farmer/crops/add` (`Add Crop`).
4. **[Low] Literal Markdown Backticks in UI Copy on `/farmer/assistant`**
   - *Cause:* `FarmerAssistantPage.tsx` rendered tool names wrapped in literal backtick characters instead of styled `<code>` elements.

---

## 3. Fixes Implemented & Re-Verified

| Fix | File Modified | Verification After Fix |
| :--- | :--- | :--- |
| Moved inline desktop nav/auth links and `Demo Views` workspace switcher from `md:` (`768px`) to `lg:` (`1024px+`), enabled `compact` `LanguageSwitcher` in the navbar, and moved the hamburger/drawer breakpoint to `lg:hidden` | [Navbar.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/components/layout/Navbar.tsx) | Re-tested at `768x1024` across `/`, `/farmer/dashboard`, `/farmer/crops`, `/farmer/prices`, `/buyer/marketplace`, `/admin/dashboard`: `overflows: []`, `headerRight = 752.7px`, drawers open & close cleanly |
| Added `overflow-hidden`, `min-w-0 flex-1`, `break-words`, `text-xl sm:text-2xl`, and `h-10 w-10` sizing inside `StatCard` | [StatCard.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/components/ui/StatCard.tsx) | Re-tested at `1280x800` on `/farmer/dashboard` & `/admin/dashboard`: card `right=1233`, icon `right=1212` (`21px` inner clearance) |
| Added `end` prop to sidebar `<NavLink>` items | [Sidebar.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/components/layout/Sidebar.tsx) | Re-tested `/farmer/crops/add`: only `"Add Crop"` highlighted (`bg-gold`), `"My Crops"` inactive |
| Replaced literal backticks with styled `<code>` badges | [FarmerAssistantPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/farmer/FarmerAssistantPage.tsx) | Re-tested `/farmer/assistant`: 5 styled `<code>` badges rendered, 0 literal backticks |
| Converted all 19 page imports in router to `React.lazy` + `<Suspense>` with centered `LoadingSpinner` fallback | [App.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/App.tsx) | Verified lazy routes load cleanly with 0 console/page errors and major bundle reduction |

---

## 4. `npm audit` Findings

Ran `npm audit --json` inside `frontend/`: **2 vulnerabilities** reported (`1 moderate`, `1 high`, `0 critical`, `0 low`):

1. **`react-router` (Transitive dependency via `react-router-dom@^6.28.0`) — Severity: `high`**
   - Affected range: `6.0.0 - 7.18.2`
   - Advisories:
     - `GHSA-x8j4-g9rr-8j87` (**High**, CWE-400 / CWE-1333): Polynomial-time ReDoS in `matchPath` and `matchRoutes` trailing-slash handling (`>=6.0.0 <7.18.3`).
     - `GHSA-wrjc-x8rr-h8h6` (**Moderate**, CWE-601): Open redirect via backslash in `<Link>` and `useNavigate` (`>=6.0.0 <7.18.0`).
     - `GHSA-337j-9hxr-rhxg` (**Moderate**, CWE-470): Arbitrary constructor injection via `deserializeErrors()` in React Router SSR Hydration (`>=6.4.0 <7.18.0`, not applicable to client-only Vite SPA without SSR hydration).
     - `GHSA-7m2v-44vx-v55w` (**Moderate**, CWE-601): Open redirect via tab character in `redirect()` paths (`>=6.4.0 <7.18.3`).
2. **`react-router-dom` (Direct dependency `^6.28.0`) — Severity: `moderate`**
   - Affected range: `6.0.0-alpha.0 - 7.17.0` (via `react-router`).
   - **Remediation Available:** Major upgrade to `react-router-dom@7.18.7` (`isSemVerMajor: true`). Deferred from Phase 1.1 to avoid introducing breaking major-version router changes; track for a planned dependency upgrade or Phase 10 hardening if `react-router-dom` v7 migration is desired.

---

## 5. Bundle Optimization Results (`React.lazy` + `Suspense`)

| Metric | Before Code Splitting | After Code Splitting | Change |
| :--- | :--- | :--- | :--- |
| **Main Entry JS (`index-*.js`)** | `736.29 kB` (gzip `201.57 kB`) | `200.94 kB` (gzip `64.49 kB`) | **-72.7%** (`-68.0%` gzip) |
| **Chart Vendor Chunk (`BarChart-*.js`)** | Bundled into main entry | `396.64 kB` (gzip `109.02 kB`) | Loaded only on chart routes |
| **Route Chunks (19 lazy pages)** | Bundled into main entry | `2.04 kB` – `12.72 kB` each | On-demand route loading |
| **CSS Bundle (`index-*.css`)** | `30.86 kB` (gzip `5.62 kB`) | `31.12 kB` (gzip `5.66 kB`) | Stable |
| **Vite >500 kB Chunk Warning** | Present (`736.29 kB`) | **Eliminated** (0 warnings) | Resolved |

---

## 6. Final Build & Typecheck Results

Executed inside `frontend/` after all QA fixes and code-splitting changes:
- `npm run typecheck` (`tsc --noEmit`): **Passed** (exit code `0`, 0 errors).
- `npm run build` (`tsc -b && vite build`): **Passed** (exit code `0`, `2039` modules transformed, built in `7.52s`, 0 warnings).
