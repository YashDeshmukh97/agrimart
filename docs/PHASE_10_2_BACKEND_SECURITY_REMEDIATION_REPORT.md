# MandiMitra — Phase 10.2 Backend Dependency Security Remediation & Full Regression Report

**Date:** 2026-12-07  
**Phase:** 10.2 — Backend Dependency Security Remediation & Full Regression  
**Python Environment:** Python `3.13.12` (`backend/.venv`)  
**Database:** PostgreSQL 16 (`mandimitra-postgres`, Alembic `20261204_0007 (head)`)  
**Status:** **Completed with Documented Environment/Infrastructure Scope** (`pip_audit`: `No known vulnerabilities found`; `npm audit`: `0` vulnerabilities; clean venv install & 60/60 backend/PostgreSQL/4-role E2E regression passed; `docker build` blocked by local Docker Hub TLS CA; multi-worker Redis rate limiting deferred to production infrastructure phase)

---

## 1. Initial Dependency Baseline

Before applying Phase 10.2 upgrades, [requirements.txt](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/requirements.txt) and `backend/.venv` had:
- `fastapi==0.115.6` (`Requires-Dist: starlette<0.42.0,>=0.40.0`)
- `starlette==0.41.3`
- `PyJWT==2.10.1`
- `python-multipart==0.0.20`
- `python-dotenv==1.0.1`
- `pytest==8.3.4`
- `pip==25.3`
- Unchanged runtime pins: `uvicorn[standard]==0.34.0`, `sqlalchemy==2.0.36`, `alembic==1.14.0`, `psycopg[binary]==3.2.3`, `pydantic==2.10.4`, `pydantic-settings==2.7.0`, `argon2-cffi==23.1.0`, `email-validator==2.2.0`, `httpx==0.28.1`
- Workspace Git status: Not a Git repository (`fatal: not a git repository`).
- Alembic current revision: `20261204_0007 (head)` (no schema changes required or made in Phase 10.2).

---

## 2. Initial Vulnerability Audit (`pip_audit` Baseline)

Running `.\.venv\Scripts\python.exe -m pip check` returned `No broken requirements found.`, and `.\.venv\Scripts\python.exe -m pip_audit` (`2.10.1`, scanning **65** packages) reported **62 findings across 6 packages** (**37 unique advisories** after deduplicating dual OSV/PyPI source rows):

| Package | Initial Version | Unique Advisories (Dual Total) | Advisory IDs & CVEs | Patched Versions Reported |
| :--- | :--- | :--- | :--- | :--- |
| **`starlette`** | `0.41.3` | **7** (`14` rows) | `PYSEC-2026-1941` (`CVE-2025-54121`), `PYSEC-2026-1942` (`CVE-2025-62727`), `PYSEC-2026-161` (`CVE-2026-48710`), `PYSEC-2026-2281` (`CVE-2026-48818`), `PYSEC-2026-2280` (`CVE-2026-48817`), `PYSEC-2026-249` (`CVE-2026-54283`), `PYSEC-2026-248` (`CVE-2026-54282`) | `0.47.2`, `0.49.1`, `1.0.1`, `1.1.0`, `1.3.0`, `1.3.1` |
| **`PyJWT`** | `2.10.1` | **17** (`22` rows) | `PYSEC-2025-183` (`CVE-2025-45768`), `PYSEC-2026-120` (`CVE-2026-32597`), `PYSEC-2026-175..179` (`CVE-2026-48522..48526`), `PYSEC-2026-4140..4141` (`CVE-2026-101917..101918`), `PYSEC-2026-4144..4145` (`CVE-2026-102267..102268`), `PYSEC-2026-4147..4149` (`CVE-2026-102269..102271`), `PYSEC-2026-4152` (`CVE-2026-102274`), `PYSEC-2026-4183` (`CVE-2026-102275`), `GHSA-pxh4-856f-4h89` | `2.12.0`, `2.12.1`, `2.13.0`, `2.14.0`, `2.15.0` |
| **`python-multipart`** | `0.0.20` | **6** (`12` rows) | `PYSEC-2026-1852` (`CVE-2026-24486`), `PYSEC-2026-3036..3040` (`CVE-2026-53538..53540`, `CVE-2026-40347`, `CVE-2026-42561`) | `0.0.22`, `0.0.26`, `0.0.27`, `0.0.30`, `0.0.31` |
| **`python-dotenv`** | `1.0.1` | **1** (`2` rows) | `PYSEC-2026-2270` (`CVE-2026-28684`) | `1.2.2` |
| **`pytest`** | `8.3.4` | **1** (`2` rows) | `PYSEC-2026-1845` (`CVE-2025-71176`) | `9.0.3` |
| **`pip`** | `25.3` | **5** (`10` rows) | `PYSEC-2026-196` (`CVE-2026-8643`), `PYSEC-2026-1796` (`CVE-2026-1703`), `PYSEC-2026-2875` (`CVE-2026-3219`), `PYSEC-2026-2876` (`CVE-2026-6357`), `PYSEC-2026-3721` (`CVE-2026-13346`) | `26.0`, `26.1`, `26.1.2`, `26.2` |

---

## 3. Package Upgrade Decisions & Versions

No `--force`, `--no-deps`, or vulnerability suppression flags were used. Every upgrade passed PyPI dependency constraint resolution (`pip install --dry-run`) and `pip check`:

| Package | Classification | Old Version | New Version | Action Taken & Rationale |
| :--- | :--- | :--- | :--- | :--- |
| **`fastapi`** | Runtime | `0.115.6` | **`0.165.2`** | **Upgraded with Starlette**; unlocks `starlette>=1.6.0` cleanly on Python `>=3.11` (`python:3.12-slim` in Dockerfile & `3.13.12` local) while keeping `pydantic==2.10.4` and `anyio==4.16.0` satisfied. |
| **`starlette`** | Runtime | `0.41.3` | **`1.10.0`** | **Upgraded together with FastAPI** and explicitly pinned in [requirements.txt](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/requirements.txt); clears all 7 Starlette advisories. |
| **`PyJWT`** | Runtime | `2.10.1` | **`2.15.1`** | **Upgraded**; clears all reported PyJWT advisories while preserving symmetric `HS256`-only signing/verification, `iss`/`aud` validation, mandatory claim requirements, and refresh rotation. |
| **`python-multipart`** | Runtime | `0.0.20` | **`0.0.34`** | **Upgraded**; clears all 6 form/multipart parsing advisories while preserving public binary-upload exclusion. |
| **`python-dotenv`** | Runtime | `1.0.1` | **`1.2.4`** | **Upgraded**; clears `PYSEC-2026-2270`; runtime only reads configuration via `pydantic-settings` without rewriting `.env` files. |
| **`pytest`** | Dev / Test | `8.3.4` | **`9.2.0`** | **Upgraded** after verifying compatibility with `anyio==4.16.0`, `pluggy==1.7.0`, and all existing fixtures in [conftest.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/conftest.py). |
| **`pip`** | Build / Tooling | `25.3` | **`26.3`** | **Upgraded** in local `.venv` and enforced via `pip install --upgrade "pip>=26.3"` in [Dockerfile](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/Dockerfile). |
| **`SQLAlchemy`, `pydantic`, `pydantic-settings`, `alembic`, `argon2-cffi`, `uvicorn`, `psycopg`, `httpx`** | Runtime / Test | Unchanged | Unchanged | Zero advisories in `pip_audit`; left untouched (`httpx==0.28.1` triggers 1 informational `TestClient` `httpx2` deprecation warning). |

New transitive packages cleanly installed by `fastapi==0.165.2`: `annotated-doc==0.0.7`, `opentelemetry-api==1.46.1`, `typing-inspection==0.4.5`.

---

## 4. Compatibility Analysis & FastAPI/Starlette Code Adjustments

1. **Python & Docker Baseline:** `fastapi==0.165.2` requires `Python >= 3.11`; both local Python (`3.13.12`) and [Dockerfile](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/Dockerfile) (`FROM python:3.12-slim`) satisfy this requirement.
2. **RFC 9110 Status Constant Updates:** `starlette==1.10.0` deprecated `HTTP_413_REQUEST_ENTITY_TOO_LARGE` and `HTTP_422_UNPROCESSABLE_ENTITY` (emitting 16 `StarletteDeprecationWarning` warnings during initial testing). Updated cleanly to RFC 9110 equivalents (`413` and `422` wire behavior identical) across:
   - [security_middleware.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/security_middleware.py) (`HTTP_413_CONTENT_TOO_LARGE`)
   - [exceptions.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/exceptions.py) (`HTTP_422_UNPROCESSABLE_CONTENT`)
   - [bid_service.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/bid_service.py), [marketplace_service.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/marketplace_service.py), [logistics_service.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/logistics_service.py) (`HTTP_422_UNPROCESSABLE_CONTENT`)
3. **Middleware, ContextVar & Streaming Request Bodies:** Verified that `SecurityHardeningMiddleware` ([security_middleware.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/security_middleware.py)), `CORSMiddleware` ordering in [main.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/main.py), `X-Request-ID` `ContextVar` propagation into `AdminAuditLog.request_id`, negative/oversized `Content-Length` enforcement (`413`), and downstream `await request.body()` in [webhooks.py / payments.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/payments.py) work identically under `fastapi==0.165.2` + `starlette==1.10.0` (including streamed bodies with omitted `Content-Length`).
4. **Rate Limiter Documentation:** Updated Section 7.3 item 6 of [SYSTEM_ARCHITECTURE.md](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docs/SYSTEM_ARCHITECTURE.md) documenting single-process bounds, multi-worker (`N × limit`) isolation, trusted-proxy `X-Forwarded-For` handling, and Redis `ZSET`/Lua shared-store requirements without implementing Redis in Phase 10.2.

---

## 5. JWT, Multipart, Middleware & Dotenv Verification

Added 3 dedicated regression suites in [test_security_remediation.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_security_remediation.py):

1. **`test_jwt_algorithm_confusion_issuer_audience_and_claims_enforced` (`PyJWT==2.15.1`):**
   - Verified [security.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/security.py) uses `HS256` exclusively (`algorithms=[settings.JWT_ALGORITHM]`) with no `PyJWKClient` / JWKS lookups.
   - Verified `401` rejection for `alg="none"`, `HS384`/`HS512` signed with the same secret (algorithm confusion blocked), wrong `iss`, wrong `aud`, and missing `jti`/`type`/`iat` claims (alongside existing expiry, bad-signature, malformed-UUID, rotation, reuse family revocation, logout/logout-all, and password-change tests).
2. **`test_multipart_negative_length_and_middleware_body_stream` (`python-multipart==0.0.34`, `starlette==1.10.0`):**
   - Verified multipart upload payloads and malformed multipart boundaries against JSON endpoints fail cleanly with `422 VALIDATION_ERROR` and write zero files.
   - Verified negative `Content-Length: -5` returns `413 PAYLOAD_TOO_LARGE`.
   - Verified streaming bodies without `Content-Length` exceeding `MAX_REQUEST_BODY_BYTES` return `413 PAYLOAD_TOO_LARGE`, while valid streamed JSON bodies (`/api/v1/auth/login`) and streamed webhook payloads (`/api/v1/payments/webhooks/razorpay` calling `await request.body()`) pass downstream cleanly with preserved `X-Request-ID`.
3. **`test_dotenv_settings_precedence_and_secret_guard` (`python-dotenv==1.2.4`):**
   - Verified codebase does not use `set_key()`/`unset_key()`, `.env` loading succeeds without file modification, process environment variables override `.env` precedence cleanly, and `APP_ENV="production"` rejects weak/placeholder `JWT_SECRET_KEY` values (`<32` chars or `"replace-with"`).

---

## 6. Docker & Clean Environment Verification

- **Clean Python 3.13 Virtual Environment Install (PASSED):** Created an isolated fresh `venv`, upgraded `pip>=26.3`, ran `pip install -r backend/requirements.txt` and `pip check`, and observed **`No broken requirements found.`** (`exit 0`).
- **Local `docker build` Verification (BLOCKED BY ENVIRONMENT TLS CA):**
  Running `docker build -t mandimitra-backend-p102 ./backend` failed at Docker Hub registry authentication fetching `docker.io/library/python:3.12-slim`:
  `failed to fetch oauth token: Post "https://auth.docker.io/token": tls: failed to verify certificate: x509: certificate signed by unknown authority`
  (No `python:3.12-slim` image was pre-cached in local Docker storage). Because `docker-compose.yml` only manages `postgres:16-alpine` (which ran locally cleanly), backend runtime packaging inside Docker should be verified once the build host trusts Docker Hub TLS roots / corporate proxy CA certificates.

---

## 7. Final Audit Output (`pip check` & `pip_audit`)

Executed inside `backend/` after all upgrades and code edits:
- `.\.venv\Scripts\python.exe -m pip check` -> **`No broken requirements found.`**
- `.\.venv\Scripts\python.exe -m pip_audit` -> **`No known vulnerabilities found`** (`exit 0`, **0** remaining advisories across **68** installed packages).

*(Classification note: `CVE-2025-45768` (`PYSEC-2025-183`) against `PyJWT==2.10.1` no longer fires in `pip_audit` on `PyJWT==2.15.1`; strong secret validation remains enforced in [config.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/config.py) regardless.)*

---

## 8. Post-Upgrade Automated & Browser Regression Results

### 8.1 Backend Suite & PostgreSQL 16 Concurrency (`60 passed, 0 failed`)
Executed via `.\.venv\Scripts\python.exe -m alembic current` (`20261204_0007 (head)`) and `.\.venv\Scripts\python.exe -m pytest -v`:
- **`60 passed, 3 warnings in 59.82s`** (`0` failures, `0` skipped; remaining warnings are 1 `httpx2` notice in `starlette.testclient` and 2 deliberate `InsecureKeyLengthWarning` warnings emitted while generating forged `HS384`/`HS512` test vectors).
- **All 7 live PostgreSQL 16 concurrency tests PASSED** (`test_postgresql_concurrent_refresh_rotation_and_replay_revocation`, `test_postgresql_concurrent_crop_archive_delete_and_dashboard_sql`, `test_postgresql_phase6_bidding_concurrency`, `test_postgresql_phase7_order_concurrency`, `test_postgresql_phase8_payment_concurrency`, `test_postgresql_phase9_logistics_concurrency`, `test_postgresql_phase10_admin_concurrency`).
- All auth, RBAC, middleware, payment/webhook/refund, marketplace, crop, bidding, order, logistics, and admin audit tests passed.

### 8.2 Frontend Vulnerability, Typecheck & Build
- `npm audit`: **`found 0 vulnerabilities`** (`react-router-dom@7.18.7`, `react-router@7.18.7`).
- `npm run typecheck`: **Passed (`0` errors)**.
- `npm run build`: **Passed (`0` errors, `9.47s`, 2081 modules transformed)**.

### 8.3 Live Four-Role Chromium E2E Regression (`1edc0cf0-4af6-4808-a73e-5d4f0b908002`)
Verified against live Vite (`http://127.0.0.1:5173`) and upgraded FastAPI/Starlette (`http://127.0.0.1:8000` + PostgreSQL 16):
- **Public & Unauthenticated Routes:** `/` loaded (`200`), logged-out `/admin/dashboard` redirected to `/login`, unknown route `/unknown-phase102-route` rendered 404 with Home link.
- **Admin (`9800000001`):** Verified `/admin/dashboard` + 10 Admin sub-routes, verified all HTTP security headers (`Cache-Control: no-store`, `Pragma: no-cache`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `X-Request-ID`, CORS `Allow-Origin`), `en`/`hi`/`mr` language switching, and RoleGuard blocking `/farmer/dashboard` & `/buyer/dashboard`.
- **Farmer (`9681111041`):** Verified `/farmer/dashboard`, `/farmer/crops`, `/farmer/bids`, `/farmer/orders`, `/farmer/deliveries`, `/farmer/profile`, and RoleGuard blocks.
- **Buyer (`9681111055`):** Verified `/buyer/dashboard`, `/buyer/marketplace` URL filter query sync (`?category=Vegetables&min_quantity=10` and Reset), `/buyer/bids`, `/buyer/orders`, `/buyer/deliveries`, `/buyer/profile`, and RoleGuard blocks.
- **Transporter (`9811223344`):** Verified `/transporter/dashboard`, `/transporter/deliveries`, `/transporter/profile`, and RoleGuard blocks.
- **Desktop (`1280x800`) & Mobile (`375x812`) Responsiveness:** Zero horizontal overflow verified on `/admin/dashboard`, `/buyer/marketplace`, and `/transporter/dashboard` (`maxRightEdge = 360 <= 375`).
- **Telemetry:** **`0` console errors, `0` page errors, `0` HTTP >= 400 responses**.

---

## 9. Exact Commands Executed
```powershell
backend\.venv\Scripts\python.exe -m pip check
backend\.venv\Scripts\python.exe -m pip_audit
backend\.venv\Scripts\python.exe -m pip install --dry-run --upgrade fastapi starlette PyJWT python-multipart python-dotenv pytest pip
backend\.venv\Scripts\python.exe -m pip install --upgrade "pip==26.3" "fastapi==0.165.2" "starlette==1.10.0" "PyJWT==2.15.1" "python-multipart==0.0.34" "python-dotenv==1.2.4" "pytest==9.2.0"
docker build -t mandimitra-backend-p102 ./backend   # Blocked by local TLS CA fetching python:3.12-slim
python -m venv <clean_venv> && pip install --upgrade "pip>=26.3" && pip install -r backend\requirements.txt && pip check
backend\.venv\Scripts\python.exe -m alembic current
backend\.venv\Scripts\python.exe -m pytest -v
frontend> npm audit && npm run typecheck && npm run build
```

---

## 10. Remaining Production Risks & Stop Condition

1. **Docker Build Registry TLS Verification:** Running `docker build` cleanly on a CI/deployment runner with trusted TLS access to Docker Hub remains required before container image release.
2. **Multi-Worker Production Rate Limiting:** In-memory sliding-window buckets must move to Redis (`ZSET`/Lua + trusted proxy extraction) before deploying with `--workers > 1` or multiple replicas.
3. **Scope Boundary:** Phase 11, live Razorpay activation, Redis implementation, and production deployment were **not** started.
