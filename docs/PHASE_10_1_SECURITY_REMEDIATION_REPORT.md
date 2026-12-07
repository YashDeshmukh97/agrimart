# MandiMitra — Phase 10.1 Security Remediation Report

**Date:** 2026-12-07  
**Phase:** Phase 10.1 — Focused Security Remediation Patch  
**Frontend Target:** `react-router-dom@7.18.7` / `react-router@7.18.7` (React `18.3.1`, Vite `6.4.6`, TypeScript `5.9.3`)  
**Backend Baseline:** Python `3.13.12`, FastAPI `0.115.6`, Starlette `0.41.3`, PyJWT `2.10.1`, PostgreSQL 16 (Alembic `20261204_0007 (head)`)  
**Status:** Completed (Frontend advisories resolved cleanly; Backend CVEs audited & documented with compatibility analysis; Rate Limiter Redis design prepared; Full regression suite and 4-role Chromium E2E verified)

---

## 1. React Router Vulnerability Remediation

### 1.1 Pre-Upgrade Inspection & Reported Advisories
Prior to dependency changes, [package.json](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/package.json) specified `"react-router-dom": "^6.28.0"` and `package-lock.json` resolved:
- `react-router-dom`: **`6.30.6`**
- `react-router`: **`6.30.6`**

`npm audit` flagged **2 vulnerabilities** (1 high, 1 moderate) in `react-router` (`6.0.0 - 7.18.2`):
- **`GHSA-x8j4-g9rr-8j87`** (High): Polynomial-time ReDoS in `matchPath` and `matchRoutes` trailing-slash handling.
- **`GHSA-wrjc-x8rr-h8h6`** (Moderate): Open redirect via backslash in `<Link>` and `useNavigate` (`CVE-2025-68470` bypass).
- **`GHSA-337j-9hxr-rhxg`** (Moderate): Arbitrary Constructor Injection via `deserializeErrors()` in React Router SSR Hydration.
- **`GHSA-7m2v-44vx-v55w`** (Moderate): Open redirect via tab character in `redirect()` paths (`CVE-2026-53669` / `CVE-2026-40181` normalization bypass).

### 1.2 Compatibility & Breaking-Change Assessment
All 28 consumer files in `frontend/src` were audited before changing dependencies:
1. **React / Runtime Peer Compatibility:** `react-router-dom@7.18.7` (`npm view react-router-dom@7.18.7 peerDependencies engines --json`) requires `react >= 18`, `react-dom >= 18`, and Node `>= 20.0.0`. The workspace runs `react@18.3.1`, `react-dom@18.3.1`, and Node `v24.21.0`.
2. **Router API Surface:** Every React Router import in `frontend/src` uses strictly Declarative Library Mode from `'react-router-dom'`: `BrowserRouter`, `Routes`, `Route`, `Outlet`, `Navigate`, `Link`, `NavLink`, `useLocation`, `useNavigate`, `useParams`, and `useSearchParams`.
3. **Loaders / SSR / Data Mode:** Zero `createBrowserRouter`, `RouterProvider`, loaders/actions, `defer`, `redirect()`, or SSR hydration APIs exist in [App.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/App.tsx) or page modules. Error handling uses a React `RouteErrorBoundary` class component wrapping `<Suspense>` and `<Routes>`.
4. **Navigation Targets & Guards:** All routes in [routeConfig.ts](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/routes/routeConfig.ts), [RouteGuards.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/components/layout/RouteGuards.tsx) (`ProtectedRoute`, `RoleGuard`, `PublicOnlyRoute`), `<Link>`, `<NavLink>`, and `navigate(...)` calls resolve absolute `/` paths without relying on relative splat semantics or `window.location` parsing during route transitions.

### 1.3 Applied Migration
Executed standard upgrade without `--force`:
```powershell
npm install react-router-dom@^7.18.7
```
Updated versions locked cleanly in [package.json](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/package.json) and `frontend/package-lock.json`:
- `react-router-dom`: **`7.18.7`**
- `react-router`: **`7.18.7`**
- No route path, authorization guard, or application architecture changes were required.

---

## 2. Frontend Vulnerability Verification (Post-Upgrade)

Executed inside `frontend/` after installing `react-router-dom@7.18.7`:
- **`npm audit`:** `audited 178 packages` -> **`found 0 vulnerabilities`**
- **`npm audit --json`:**
  ```json
  {
    "vulnerabilities": {
      "info": 0,
      "low": 0,
      "moderate": 0,
      "high": 0,
      "critical": 0,
      "total": 0
    },
    "dependencies": {
      "prod": 52,
      "dev": 176,
      "optional": 53,
      "total": 227
    }
  }
  ```

---

## 3. Backend Dependency Vulnerability Verification

Executed inside `backend/` using the project virtual environment:
- **`pip check`:** **`No broken requirements found.`**
- **`pip_audit` (`2.10.1`):** Scanned **65** installed packages and reported **62 findings across 6 packages** (counting dual OSV/PyPI source matches; **31 unique advisories** below):

| Package | Installed Version | Unique Advisories Found | Patched / Fix Versions | Exposure & Compatibility Implications in MandiMitra |
| :--- | :--- | :--- | :--- | :--- |
| **`starlette`** | `0.41.3` | **7** (`PYSEC-2026-1941` / `CVE-2025-54121` / `GHSA-2c2j-9gv5-cj73`, `PYSEC-2026-1942` / `CVE-2025-62727` / `GHSA-7f5h-v6xp-fcq8`, `PYSEC-2026-161` / `CVE-2026-48710`, `PYSEC-2026-2281` / `CVE-2026-48818`, `PYSEC-2026-2280` / `CVE-2026-48817`, `PYSEC-2026-249` / `CVE-2026-54283`, `PYSEC-2026-248` / `CVE-2026-54282`) | `0.47.2`, `0.49.1`, `1.0.1`, `1.1.0`, `1.3.0`, `1.3.1` | **Pinned compatibility constraint:** Installed `fastapi==0.115.6` declares `Requires-Dist: starlette<0.42.0,>=0.40.0` in package metadata. Upgrading `starlette` standalone violates FastAPI's dependency bounds and requires a coordinated FastAPI upgrade (e.g., FastAPI `0.135+`/`0.165+`) plus full ASGI/middleware/exception-handler validation. Note: MandiMitra does not mount `StaticFiles`, `FileResponse` Range handlers, or `HTTPEndpoint` without `methods=`, though Host/`request.url`/form-parsing defenses improve upon a coordinated FastAPI+Starlette upgrade. |
| **`PyJWT`** | `2.10.1` | **17** (`PYSEC-2025-183` / `CVE-2025-45768` [disputed, no upstream fix], `PYSEC-2026-120` / `CVE-2026-32597`, `PYSEC-2026-175..179` / `CVE-2026-48522..48526`, `PYSEC-2026-4140..4141`, `PYSEC-2026-4144..4145`, `PYSEC-2026-4147..4149`, `PYSEC-2026-4152`, `PYSEC-2026-4183`, `GHSA-pxh4-856f-4h89`) | `2.12.0`, `2.12.1`, `2.13.0`, `2.14.0`, `2.15.0` | Nearly all advisories affect `PyJWKClient` / JWKS URI fetching, asymmetric-plus-HMAC mixed algorithm allow-lists, PEM/JWK key parsing, or RFC 7797 detached JWS payloads (`"b64": false`). [security.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/security.py) uses symmetric `HS256` exclusively (`algorithms=[settings.JWT_ALGORITHM]`) with validated key length and does not use `PyJWKClient` or `crit` extensions. Upgrading to `PyJWT>=2.15.0` is compatible in API signature but requires dedicated JWT regression sign-off rather than blind upgrade. `PYSEC-2025-183` (`CVE-2025-45768`) has no upstream fix (`[]`) and is mitigated by `Settings.validate_jwt_secret` enforcing 32+ chars in staging/production. |
| **`python-multipart`** | `0.0.20` | **6** (`PYSEC-2026-1852` / `CVE-2026-24486`, `PYSEC-2026-3036..3040` / `CVE-2026-40347`, `CVE-2026-42561`, `CVE-2026-53538..53540`) | `0.0.22`, `0.0.26`, `0.0.27`, `0.0.30`, `0.0.31` | MandiMitra's JSON API does not enable `UPLOAD_DIR`/`UPLOAD_KEEP_FILENAME` file writes, and [security_middleware.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/security_middleware.py) rejects negative or oversized `Content-Length` requests with `413` before route handlers run. Upgrading to `>=0.0.31` is straightforward in a dedicated backend dependency patch after testing FastAPI form parsing compatibility. |
| **`python-dotenv`** | `1.0.1` | **1** (`PYSEC-2026-2270` / `CVE-2026-28684`) | `1.2.2` | Affects `set_key()` / `unset_key()` rewriting `.env` symlinks; MandiMitra only reads `.env` at startup via `pydantic-settings` and never calls `set_key()`/`unset_key()` at runtime. |
| **`pytest`** | `8.3.4` | **1** (`PYSEC-2026-1845` / `CVE-2025-71176`) | `9.0.3` | Test runner only (not deployed/imported in runtime API code); affects local UNIX `/tmp/pytest-of-{user}` handling. Major `9.x` upgrade may affect plugins/hooks if adopted later. |
| **`pip`** | `25.3` | **5** (`PYSEC-2026-196`, `PYSEC-2026-1796`, `PYSEC-2026-2875`, `PYSEC-2026-2876`, `PYSEC-2026-3721`) | `26.0`, `26.1`, `26.1.2`, `26.2` | Build/package installation CLI tool only; not executed at API runtime. Can be upgraded safely in container build images. |

> [!NOTE]
> Per Phase 10.1 remediation policy ("Do not blindly upgrade FastAPI, Starlette, SQLAlchemy, Pydantic or authentication dependencies"), runtime Python packages were **not** mutated in `requirements.txt` during this patch. Coordinated FastAPI (`0.115.6` -> `0.135+/0.165+`) + Starlette (`0.41.3` -> `>=1.3.1`), `PyJWT` (`>=2.15.0`), `python-multipart` (`>=0.0.31`), and `python-dotenv` (`>=1.2.2`) upgrades should be scheduled as a dedicated backend dependency maintenance release with full regression testing.

---

## 4. Rate Limiter Assessment & Redis-Backed Production Design

### 4.1 Current Implementation Audit ([security_middleware.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/security_middleware.py) & [config.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/config.py))
- **Mechanism:** `SecurityHardeningMiddleware` maintains an in-process dictionary `_rate_buckets: dict[str, deque[float]]` guarded by a single `threading.Lock()` using `time.monotonic()` across a 60-second sliding window.
- **Scoped Routes & Limits:**
  - `auth` (`/api/v1/auth/login`, `/register`, `/refresh`): `RATE_LIMIT_AUTH_PER_MINUTE = 60`
  - `payments` (`POST`/`PATCH` under `/api/v1/payments/*`): `RATE_LIMIT_PAYMENT_PER_MINUTE = 60`
  - `admin_export` (`/api/v1/admin/reports/*/export`): `RATE_LIMIT_ADMIN_EXPORT_PER_MINUTE = 30`
- **Client Key:** `_client_ip(request)` uses `request.client.host`, intentionally ignoring raw untrusted `X-Forwarded-For` headers when no trusted reverse proxy is configured.
- **Rejection Envelope:** Returns `429 Too Many Requests` (`code: "RATE_LIMIT_EXCEEDED"`) with `Retry-After` and `X-Request-ID`, wrapped by outer `CORSMiddleware`.

### 4.2 Worker Isolation & Deployment Limitations
1. **Multi-Worker Isolation:** Running Uvicorn with `--workers N > 1` or Gunicorn spawns separate OS processes, each holding an independent `_rate_buckets` map. A client gets `N × limit` effective requests per minute unless sticky load balancing is guaranteed (and even then, worker restarts drop limits).
2. **Multi-Container / Horizontal Scaling:** Across Kubernetes pods or multiple ECS/Railway replicas, process memory cannot coordinate throttling state across instances.
3. **Reverse Proxy IP Accuracy:** Behind Nginx/Cloudflare/ALB without a trusted proxy middleware (`ProxyHeadersMiddleware` configured strictly with trusted proxy CIDRs), `request.client.host` resolves to the load balancer's internal IP rather than the end client IP, causing all users to share one rate bucket.
4. **Memory Growth:** `_rate_buckets` prunes timestamps inside a bucket when that bucket is next hit, but idle client keys stay in the dictionary until process restart. A distributed scan across thousands of unique IPs grows process memory slowly if unpurged.

### 4.3 Shared-Store Requirements & Future Redis-Backed Design
Redis was **not** added now because local development and Phase 10 target single-instance execution without extra container dependencies. For multi-worker production deployment:
1. **Protocol & Interface Abstraction:** Introduce a `RateLimiterBackend` protocol (`check_and_increment(key: str, limit: int, window_seconds: int) -> tuple[bool, int]`) with `InMemorySlidingWindowBackend` (default when `REDIS_URL` is unset in dev/test) and `RedisSlidingWindowBackend` (required in `production` multi-worker configs).
2. **Atomic Redis Sliding Window (Lua Script + `ZSET`):**
   - Key format: `rl:{scope}:{client_identity}` (using trusted proxy-extracted client IP, plus `user:{id}` secondary key for authenticated payment/export abuse).
   - Execute a single atomic Lua script per request (`ZREMRANGEBYSCORE key 0 (now - window)`, `ZCARD key`; if `< limit`, `ZADD key now unique_member` + `PEXPIRE key window_ms`; else compute `Retry-After` from oldest member score).
   - Automatic `PEXPIRE` guarantees bounded Redis memory without periodic full-table sweeps.
3. **Failure Policy:** Configure `RATE_LIMIT_FAIL_MODE` (`open` vs `closed`): fail-open with structured warning logs on auth reads if Redis experiences a brief network blip, or fail-closed on high-cost exports/mutations depending on risk appetite.
4. **Trusted Proxy Extraction:** Only parse `X-Forwarded-For` rightmost non-trusted hop when `TRUSTED_PROXIES` matches `request.client.host`.

---

## 5. Regression Testing Results (Executed Post-Upgrade)

All checks below ran **after** upgrading `react-router-dom` & `react-router` to `7.18.7`:

### 5.1 Backend Regression & PostgreSQL 16 Concurrency (`57 passed, 0 failed`)
- `alembic current`: **`20261204_0007 (head)`**
- `.\.venv\Scripts\python.exe -m pytest -v`: **`57 passed, 1 warning in 80.53s`** (`0` failures; `1` existing Starlette/AnyIO `BlockingPortal` deprecation warning)
- Covered all 7 live PostgreSQL 16 concurrency suites (`test_postgresql_concurrent_refresh_rotation_and_replay_revocation`, `test_postgresql_concurrent_crop_archive_delete_and_dashboard_sql`, `test_postgresql_phase6_bidding_concurrency`, `test_postgresql_phase7_order_concurrency`, `test_postgresql_phase8_payment_concurrency`, `test_postgresql_phase9_logistics_concurrency`, `test_postgresql_phase10_admin_concurrency`), Admin RBAC/audit/security middleware tests, migrations, models, auth, crops, marketplace, bids, orders, payments, and logistics.

### 5.2 Frontend Typecheck & Production Build
- `npm run typecheck` (`tsc --noEmit`): **Passed (`0` errors)**
- `npm run build` (`tsc -b && vite build`): **Passed (`0` errors, `7.86s`, 2081 modules transformed)**

### 5.3 Live 4-Role Browser E2E Verification (`f1e82961-5ce1-4e74-a675-f07bb3cd5d31`)
Verified against live Vite (`http://127.0.0.1:5173`) and FastAPI/PostgreSQL 16 (`http://127.0.0.1:8000`):
- **Public & Unauthenticated Guards:** `/` loaded cleanly; logged-out visit to `/admin/dashboard` redirected to `/login`; unknown route `/non-existent-phase101` rendered `404` `NotFoundPage` with working `Return to Home` link.
- **Admin Role (`9800000001`):** Navigated across all 12 Admin routes (`/admin/users`, `/admin/farmers`, `/admin/buyers`, `/admin/crops`, `/admin/orders`, `/admin/bids`, `/admin/payments`, `/admin/logistics`, `/admin/audit-logs`, `/admin/reports`, `/admin/analytics`, `/admin/profile`); RoleGuard blocked `/farmer/dashboard` & `/buyer/dashboard` (`Access Restricted`); **English (`Admin Control Center`) -> Hindi (`एडमिन नियंत्रण केंद्र`) -> Marathi (`अॅडमिन नियंत्रण केंद्र`) -> English** switching verified.
- **Farmer Role (`9681111041`):** Verified `/farmer/dashboard`, `/farmer/crops`, `/farmer/bids`, `/farmer/orders`, `/farmer/deliveries`, `/farmer/profile`; RoleGuard blocked `/admin/dashboard` & `/buyer/dashboard`.
- **Buyer Role (`9681111055`):** Verified `/buyer/dashboard`, `/buyer/marketplace` (`useSearchParams` filter sync `?category=Vegetables` + `&search=Onion` + reset), `/buyer/bids`, `/buyer/orders`, `/buyer/deliveries`, `/buyer/profile`; RoleGuard blocked `/admin/dashboard` & `/transporter/dashboard`.
- **Transporter Role (`9811223344`):** Verified `/transporter/dashboard`, `/transporter/deliveries`, `/transporter/profile` (`Transporter Profile`); RoleGuard blocked `/admin/dashboard` & `/farmer/dashboard`.
- **Desktop (`1280x800`) & Mobile (`375x812`) Responsive Checks:** Verified `0` horizontal overflow on `/admin/dashboard` (Desktop `maxRightEdge = 1232.67px <= 1280px`; Mobile `maxRightEdge = 360px <= 375px`), `/buyer/marketplace` (`375x812` width `360px`), and `/transporter/dashboard` (`375x812` width `360px`).
- **Telemetry:** `0` console/page/React Router errors; `0` failed API calls during Farmer, Buyer, and Transporter flows (1 transient pre-refresh `401` on `GET /api/v1/notifications?limit=15` during Admin session prior to subsequent `200 OK` responses).

---

## 6. Remaining Risks & Stop Condition

1. **Deferred Python Dependency Maintenance:** Coordinated FastAPI + Starlette, PyJWT, `python-multipart`, and `python-dotenv` upgrades are documented above and intentionally deferred to avoid unvalidated breaking changes across FastAPI/auth layers.
2. **Single-Process Rate Limiting:** Current rate limiting relies on in-memory process state; multi-worker production hosting must implement the Redis design in Section 4.3.
3. **Scope Boundary:** Phase 11 (PWA, Capacitor Android APK, Mandi Price Intelligence, Kisan Sahayak AI, live Razorpay activation, production deployment) has **not** been started.
