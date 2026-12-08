# MandiMitra — Phase 11.9 Container Runtime Verification & Infrastructure Closure Report

**Date:** 2026-12-08
**Phase:** 11.9 — Container Runtime Verification & Infrastructure Closure
**Database:** PostgreSQL 16 (`mandimitra-postgres`, Alembic `20261204_0007 (head)`)
**Redis:** Official **Redis `7.4.2`** compiled & run in Ubuntu WSL2 (`127.0.0.1:6379`) + `redis==7.4.1` Python client
**Python Runtimes Tested:** **Python `3.12.16`** (clean WSL2 Linux venv matching `python:3.12-slim`) and **Python `3.13.12`** (Windows host `.venv`)
**Status:** **Closed with Local Docker Build Blocked by Proxy TLS CA**
*(Python 3.12 compatibility, Redis `7.4.2` runtime parity, `65/65` backend tests on both Python 3.12 and 3.13, Uvicorn `--proxy-headers` / `--no-proxy-headers` spoof resistance, `NO_PROXY` alignment, Nginx `X-Forwarded-For` sanitization, full-commit SHA pinning in CI, frontend build, and live 4-role Chromium E2E all passed. Docker Hub image pulls / `docker build` / Compose multi-container startup remain blocked locally by Docker Desktop's `http.docker.internal:3128` proxy TLS certificate error and were NOT bypassed.)*

---

## 1. Python 3.12 vs Python 3.13 Runtime Compatibility

Because the production [backend/Dockerfile](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/Dockerfile) targets `python:3.12-slim` while local development uses Python `3.13.12`, a clean Linux `Python 3.12.16` virtual environment was provisioned inside Ubuntu WSL2 via `uv` and tested identically against live PostgreSQL 16 and Redis `7.4.2`.

| Check | Python `3.12.16` (WSL2 Linux) | Python `3.13.12` (Windows Host) | Result |
| :--- | :--- | :--- | :--- |
| Dependency install (`requirements.txt`, 68 packages) | Installed cleanly via `uv pip install` | Installed cleanly | **PASSED** |
| Dependency consistency (`python -m pip check`) | `No broken requirements found.` | `No broken requirements found.` | **PASSED** |
| Vulnerability scan (`python -m pip_audit`) | `No known vulnerabilities found` | `No known vulnerabilities found` | **PASSED** |
| Full `pytest -v` suite | **`65 passed, 3 warnings in 135.23s`** (`0` skipped) | **`65 passed, 3 warnings in 91.80s`** (`0` skipped) | **PASSED** |
| PostgreSQL 16 concurrency suite (`7/7` tests) | Passed (`7/7`, live DB) | Passed (`7/7`, live DB) | **PASSED** |
| Redis `7.4.2` & proxy tests (`5/5` tests) | Passed (`5/5`, live Redis `7.4.2`) | Passed (`5/5`, live Redis `7.4.2`) | **PASSED** |

Zero Python 3.12 incompatibilities were found across `fastapi==0.165.2`, `starlette==1.10.0`, `pydantic==2.10.4`, `pydantic-core==2.27.2`, `sqlalchemy==2.0.36`, `psycopg==3.2.3`, `alembic==1.14.0`, `redis==7.4.1`, `uvicorn==0.34.0`, `PyJWT==2.15.1`, or application modules.

---

## 2. Official Redis 7.4 Compatibility Alignment & Verification

To eliminate runtime version drift between local verification and containerized Compose/CI environments:

- Pinned [docker-compose.yml](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docker-compose.yml), [docker-compose.staging.yml](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docker-compose.staging.yml), and [.github/workflows/ci.yml](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/.github/workflows/ci.yml) from generic `redis:7-alpine` to **`redis:7.4-alpine`**.
- Compiled and ran genuine **`Redis 7.4.2`** (`/opt/redis-7.4.2/bin/redis-server --bind 127.0.0.1 --port 6379 --save "" --appendonly no`) inside Ubuntu WSL2.
- Executed [test_redis_and_infrastructure.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_redis_and_infrastructure.py) against live Redis `7.4.2` under both Python `3.12.16` and Python `3.13.12`:
  - **`test_real_redis_atomic_sliding_window_expiry_and_fail_modes` (PASSED):** Lua `ZREMRANGEBYSCORE` + `ZCARD` + `ZADD` + `PEXPIRE` atomicity under 15 concurrent threads (`5` allowed, `10` rejected), TTL expiry reset, secondary authenticated `user:{id}` export limiting (`2` allowed, 3rd `429`), and fail-open (`200`) / fail-closed (`503 RATE_LIMITER_UNAVAILABLE`) + `/api/v1/health/ready` degradation (`503`).
  - **`test_real_redis_multi_worker_uvicorn_shared_rate_limiting` (PASSED):** Verified two separate Uvicorn OS processes (`127.0.0.1:18101` and `127.0.0.1:18102`) enforcing a shared Redis `7.4.2` bucket (`RATE_LIMIT_AUTH_PER_MINUTE=4`, 5th request `429 RATE_LIMIT_EXCEEDED`).

---

## 3. Proxy, Network & TLS Hardening Alignment

Audited `uvicorn==0.34.0` (`uvicorn/middleware/proxy_headers.py`) and [razorpay_provider.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/payment_providers/razorpay_provider.py), and closed the remaining proxy/network alignment gaps:

1. **Uvicorn `--proxy-headers` / `--no-proxy-headers` Alignment ([backend/Dockerfile](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/Dockerfile)):**
   - Replaced static `--proxy-headers` (which defaults in Uvicorn to `--forwarded-allow-ips 127.0.0.1`) with runtime conditional startup:
     - When `TRUSTED_PROXY_CIDRS` is non-empty: `exec uvicorn main:app ... --proxy-headers --forwarded-allow-ips "${TRUSTED_PROXY_CIDRS}"`.
     - When `TRUSTED_PROXY_CIDRS` is empty: `exec uvicorn main:app ... --no-proxy-headers`.
   - Verified with new live OS-process test **`test_uvicorn_proxy_headers_alignment_and_spoof_resistance`** in [test_redis_and_infrastructure.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_redis_and_infrastructure.py):
     - Port `18103` (`--proxy-headers --forwarded-allow-ips 127.0.0.1/32` with `TRUSTED_PROXY_CIDRS=127.0.0.1/32`): forged leftmost header `X-Forwarded-For: 8.8.8.8, 198.51.100.25` was stripped to real peer `198.51.100.25`; switching leftmost IP to `9.9.9.9` still hit `429 RATE_LIMIT_EXCEEDED` on the 4th request (`RATE_LIMIT_AUTH_PER_MINUTE=3`).
     - Port `18104` (`--no-proxy-headers` with empty `TRUSTED_PROXY_CIDRS`): distinct `X-Forwarded-For` headers (`198.51.100.1`, `198.51.100.2`, `198.51.100.3`) were ignored completely, enforcing the direct socket peer limit (`3` allowed, 4th `429`).
2. **Edge Perimeter `X-Forwarded-For` Sanitization ([infra/nginx/staging.conf](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/infra/nginx/staging.conf)):**
   - Updated `/api/` and `/` blocks from `$proxy_add_x_forwarded_for` to `proxy_set_header X-Forwarded-For $remote_addr;` so spoofing headers submitted by external internet clients are discarded at the outermost TLS proxy.
3. **Internal Service `NO_PROXY` Bypass & Healthchecks ([backend/Dockerfile](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/Dockerfile), [docker-compose.yml](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docker-compose.yml), [docker-compose.staging.yml](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docker-compose.staging.yml)):**
   - Added `NO_PROXY=localhost,127.0.0.1,postgres,redis,backend,frontend` (and lowercase `no_proxy`).
   - Updated container `HEALTHCHECK` scripts to use `urllib.request.build_opener(urllib.request.ProxyHandler({}))` so container health probes never accidentally route via egress `HTTP_PROXY`.
4. **Outbound TLS Integrity Verification:**
   - Inspected [razorpay_provider.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/payment_providers/razorpay_provider.py): confirmed `httpx.Client` preserves default TLS certificate verification (`verify=True`), `PAYMENT_MODE` remains `test`, and `PAYMENT_ALLOW_LIVE` remains `false`.

---

## 4. Docker Build, Compose & Proxy TLS Diagnostics

- **Compose Config Validation (`PASSED`):**
  - `docker compose -f docker-compose.yml config -q` -> `exit 0` (`compose_dev=0`).
  - `docker compose -f docker-compose.staging.yml config -q` (without required secrets) -> `exit 1` (fail-closed validation rejects missing `POSTGRES_PASSWORD` and `JWT_SECRET_KEY`).
  - `docker compose -f docker-compose.staging.yml config -q` (with staging test env vars set) -> `exit 0` (`compose_staging_with_env=0`).
- **Docker Image Builds & Container Stack Startup (`BLOCKED BY LOCAL INFRASTRUCTURE`):**
  - `docker build --pull=false -t mandimitra-backend:phase11-verify ./backend` -> exited `1` (`failed to fetch oauth token: Post "https://auth.docker.io/token": tls: failed to verify certificate: x509: certificate signed by unknown authority` for `python:3.12-slim`).
  - `docker build --pull=false -t mandimitra-frontend:phase11-verify ./frontend` -> exited `1` (`x509: certificate signed by unknown authority` for `node:22-alpine` and `nginx:1.27-alpine`).
  - **Root Cause Confirmed:** `docker info` reports `HTTPProxy=http.docker.internal:3128` / `HTTPSProxy=http.docker.internal:3128` inside Docker Desktop's Linux VM, whereas Windows Internet Settings show `ProxyEnable: 0` and host TLS validates `auth.docker.io:443` directly (`Let's Encrypt YE1`, `authorized=true`). Because base images are not cached locally and TLS verification was strictly **not** weakened or bypassed, image builds and Compose multi-container execution remain **Blocked by local infrastructure**.

---

## 5. CI/CD Supply-Chain Pinning & Verification

Updated [.github/workflows/ci.yml](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/.github/workflows/ci.yml) without pushing to any remote repository or rewriting Git history:

- Pinned all third-party GitHub Actions to immutable full 40-character commit SHAs:
  - `actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4`
  - `actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065 # v5`
  - `actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020 # v4`
- Pinned Redis CI service container to `redis:7.4-alpine` and added `NO_PROXY: localhost,127.0.0.1` / `no_proxy: localhost,127.0.0.1`.
- Validated YAML structure cleanly via `yaml.safe_load`: jobs `['backend-and-infra-tests', 'frontend-audit-and-build', 'docker-validation']`.
- *(Not executed on a live GitHub Actions runner; no remote configured or pushed.)*

---

## 6. Frontend Build, Live Runtime Probes & 4-Role Browser Regression

- **Frontend Security & Build (`PASSED`):**
  - `npm audit` -> `found 0 vulnerabilities` (`exit 0`).
  - `npm run typecheck` (`tsc --noEmit`) -> `exit 0`.
  - `npm run build` (`tsc -b && vite build`) -> `2081 modules transformed`, built in `10.08s` (`exit 0`).
- **Live Stack Probes & Structured Logs (`PASSED`):**
  - Started live Uvicorn (`127.0.0.1:8000`, `LOG_FORMAT=json`, `TRUSTED_PROXY_CIDRS=127.0.0.1/32`, `--proxy-headers --forwarded-allow-ips 127.0.0.1/32`) connected to `mandimitra-postgres` (`PostgreSQL 16`, Alembic `20261204_0007 (head)`) and WSL2 `Redis 7.4.2`.
  - `GET /api/v1/health/live` -> `200 {"status":"ok","version":"0.1.0"}`.
  - `GET /api/v1/health/ready` -> `200 {"status":"ready","database":"connected","redis":"connected","rate_limit_backend":"redis","environment":"development","version":"0.1.0"}`.
  - `GET /api/v1/admin/metrics` (with Admin JWT) -> `200` reporting live HTTP counters, latency averages/maxima, `database_connected: true`, `redis_status: "connected"`, `payment_failures_total: 0`, `delivery_failures_total: 0`.
  - Confirmed structured JSON request logs (`{"timestamp":..., "level":..., "logger":"mandimitra", "request_id":..., "method":..., "route":..., "status_code":..., "duration_ms":...}`) in Uvicorn stdout logs.
- **4-Role Chromium E2E Verification (`5a4bab25-a58f-4276-bb75-3623d57d3206`, `PASSED`):**
  - Verified unauthenticated `/admin/dashboard` -> `/login` redirect and `/unknown-phase119-route` 404 -> `Return to Home` (`/`).
  - Signed in and verified **Admin** (`9800000001`), **Farmer** (`9681111041`), **Buyer** (`9681111055`), and **Transporter** (`9811223344`) dashboards, operational pages, cross-role `RoleGuard` isolation, **English -> हिन्दी -> मराठी -> English** i18n switching, desktop (`1280x800`) and mobile (`375x812`) zero horizontal overflow (`360px` container, max child `344px <= 375px`), **`0` console errors**, **`0` uncaught page errors**, and **`0` HTTP >= 400 API responses across all authenticated flows** (2 initial pre-signout `GET /api/v1/auth/me -> 401` responses occurred on the stale initial browser session before explicit sign-out).
  - After verification, cleanly stopped Uvicorn, Vite, WSL2 `Redis 7.4.2`, cleaned temporary `/tmp/py312_venv`, and stopped `mandimitra-postgres`.

---

## 7. Final Classification & Remaining External Gate

| Item | Classification |
| :--- | :--- |
| Python `3.12.16` + `3.13.12` backend compatibility, `pip check`, `pip-audit`, Alembic `20261204_0007`, `65/65` pytest | **Implemented and tested** |
| Official Redis `7.4.2` runtime parity + Lua sliding window + multi-worker Uvicorn | **Implemented and tested** |
| Uvicorn `--proxy-headers` / `--no-proxy-headers`, `NO_PROXY`, `X-Forwarded-For` edge sanitization | **Implemented and tested** |
| Frontend `npm audit`, `typecheck`, `vite build`, live `/health/*`, `/admin/metrics`, JSON logs & 4-role E2E | **Implemented and tested** |
| `docker-compose.yml` & `docker-compose.staging.yml` schema + fail-closed env validation | **Implemented and tested** |
| `.github/workflows/ci.yml` full-commit SHA pinning & YAML validation | **Implemented; not executed on remote runner** |
| Local `docker build` & multi-container Compose runtime startup | **Blocked by local infrastructure** (`http.docker.internal:3128` proxy CA `x509: certificate signed by unknown authority`) |
| Live Razorpay, public DNS deployment, Phase 12 features | **Not enabled / Not started (Stopped before Phase 12)** |
