# MandiMitra — Phase 3 Implementation Report
## Authentication, Authorization & User Profile Management

**Date:** 2026-12-04  
**Phase:** Phase 3 — Authentication, Authorization & User Profile Management  
**Database:** PostgreSQL 16 (`mandimitra-postgres`, Alembic `20261204_0001 (head)`)

---

## 1. Backend Implementation

### 1.1 Services & Business Logic
- **[auth_service.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/auth_service.py):**
  - `register_user`: Validates `role in ('farmer', 'buyer')` (rejects `admin` self-registration), enforces unique `phone` (`409 PHONE_ALREADY_EXISTS`) and case-insensitive `email` (`409 EMAIL_ALREADY_EXISTS`), hashes passwords with **Argon2id**, creates `User` + matching `FarmerProfile` or `BuyerProfile` atomically, and issues JWT access + refresh tokens (`201 Created`).
  - `login_user`: Authenticates by normalized 10-digit phone or case-insensitive email + Argon2id password check, rejects invalid credentials (`401 INVALID_CREDENTIALS`), blocks inactive accounts (`403 ACCOUNT_INACTIVE`), and returns JWT access + refresh tokens (`200 OK`).
  - `refresh_user_tokens`: Validates `type == "refresh"` JWT and active DB user, issuing a fresh token pair (`200 OK`).
- **[profile_service.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/profile_service.py):**
  - `get_full_profile`: Returns `ProfileResponse` with nested `farmer_profile` or `buyer_profile`.
  - `update_base_profile`: Updates name, `preferred_language` (`en`/`hi`/`mr`), state, district, village/city, address, and coordinates.
  - `upsert_farmer_profile` / `upsert_buyer_profile`: Role-restricted updates for farmer/buyer attributes.
  - `change_user_password`: Verifies current password (`400 INVALID_CURRENT_PASSWORD`), rejects identical password reuse (`400 PASSWORD_UNCHANGED`), and updates Argon2id digest.
- **[create_admin.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/seed/create_admin.py):**
  - Secure CLI helper (`python -m app.seed.create_admin --phone ... --password ...` or `MANDIMITRA_ADMIN_*` env vars) for provisioning Admin accounts without allowing self-registration.

### 1.2 API Endpoints Implemented
- `POST /api/v1/auth/register` ([auth.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/auth.py))
- `POST /api/v1/auth/login` ([auth.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/auth.py))
- `POST /api/v1/auth/refresh` ([auth.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/auth.py))
- `GET /api/v1/auth/me` ([auth.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/auth.py))
- `GET /api/v1/profile`, `PUT /api/v1/profile` ([profile.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/profile.py))
- `PUT /api/v1/profile/farmer`, `PUT /api/v1/profile/buyer` (role-guarded via `require_roles`)
- `PUT /api/v1/profile/password`

---

## 2. Frontend Implementation

- **Typed API Client & Token Refresh:** [client.ts](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/api/client.ts), [auth.ts](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/api/auth.ts), [profile.ts](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/api/profile.ts) — injects Bearer JWT, parses standard `{ detail, code, errors }` errors, and performs single-flight silent refresh on `401`.
- **Auth State & Route Guards:** [AuthContext.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/context/AuthContext.tsx) validates stored tokens via `GET /api/v1/auth/me` on boot and synchronizes UI language with `user.preferred_language`; [RouteGuards.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/components/layout/RouteGuards.tsx) enforces `ProtectedRoute`, `RoleGuard` (`farmer`, `buyer`, `admin`), and `PublicOnlyRoute` in [App.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/App.tsx).
- **Pages & Navigation Updates:**
  - [LoginPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/auth/LoginPage.tsx) & [RegisterPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/auth/RegisterPage.tsx) wired to live FastAPI JWT endpoints (with loading states, validation, and backend error display; fake bypass links removed).
  - [ProfilePage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/shared/ProfilePage.tsx) wired to `GET /profile`, `PUT /profile`, `PUT /profile/farmer`, `PUT /profile/buyer`, and `PUT /profile/password` (plus `/admin/profile` in [routeConfig.ts](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/routes/routeConfig.ts)).
  - [Navbar.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/components/layout/Navbar.tsx), [Sidebar.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/components/layout/Sidebar.tsx), [Footer.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/components/layout/Footer.tsx), and [LandingPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/LandingPage.tsx) updated to display authenticated user identity, verification status, and real Sign Out actions.

---

## 3. Verification Results

- **Backend Pytest (`.venv\Scripts\python.exe -m pytest -v`):** **18 passed, 0 failed** (`3.55s`, 1 Starlette `anyio.abc.BlockingPortal` deprecation warning), covering registration, duplicate phone/email rejection, `admin` self-registration rejection, phone/email login, wrong-password `401`, inactive-account `403`, token refresh, RBAC `403`, full profile CRUD, and password change.
- **Frontend Typecheck & Build (`npm run typecheck && npm run build`):** **Passed** (exit code `0`, 0 errors, `2044` modules transformed, `index-*.js` `208.22 kB`).
- **Live PostgreSQL + FastAPI + Browser End-to-End Verification (`http://localhost:5173/` -> `http://localhost:8000/api/v1` -> `mandimitra-postgres`):**
  - `GET /api/v1/health` returned `200 OK` (`status: ok`, `database: connected`).
  - Verified unauthenticated redirect from `/farmer/dashboard` -> `/login`.
  - Registered new Farmer (`Asha Kulkarni`, `9879719704`) -> `201 Created`, redirected to `/farmer/dashboard`.
  - Verified `RoleGuard` blocks Farmer from `/buyer/dashboard` and `/admin/dashboard` with `"Access Restricted"`.
  - Updated personal details (`Sinnar`) and Farmer profile (`4.5` acres, `Onion, Soybean`, `Sinnar Farmers FPO`) -> `200 OK`, persisted across full page reload from PostgreSQL.
  - Verified Sign Out -> `/login`, wrong password (`401 Invalid phone/email or password.`), and valid re-login (`200 OK`) with **0 `console.error`** and **0 uncaught page errors**.
