# MandiMitra — Phase 11.9.1 Trusted CI Docker Build & Container Runtime Verification Report

**Date:** 2026-12-08
**Phase:** 11.9.1 — Trusted CI Docker Build & Container Runtime Verification
**Trusted Docker Host:** Ubuntu `26.04` (Resolute WSL2 Linux VM) running native **`Docker Engine 29.1.3`** (`build 29.1.3-0ubuntu4.1`, `overlayfs`) + **`Docker Compose 2.40.3`** + `docker-buildx 0.30.1` (`VERIFY=0` direct TLS trust to `https://auth.docker.io/token`)
**Git Baseline:** Local branch `master`, baseline commit `efd9753` (`git remote -v`: none configured)
**Overall Phase 11 Status:** **Conditionally Closed**
*(Backend & frontend production images, multi-container development Compose runtime, container restart/recovery, staging Compose network isolation & secret guards, live health/readiness probes, Alembic `20261204_0007 (head)` migration, reverse-proxy/XFF security checks, and 4-role Chromium E2E against the containerized stack all passed cleanly with zero TLS bypasses. External remote GitHub Actions CI run and real public DNS/ACME TLS certificates remain **Implemented but unverified externally / Deferred** because no remote GitHub repository is configured or pushed and no public domain was provisioned.)*

---

## 1. Pre-CI Repository Audit & Fixes Applied

Inspected [.gitignore](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/.gitignore), [.env.example](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/.env.example), [backend/.env.example](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/.env.example), [backend/.env.staging.example](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/.env.staging.example), [frontend/.env.example](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/.env.example), [backend/Dockerfile](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/Dockerfile), [backend/.dockerignore](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/.dockerignore), [frontend/Dockerfile](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/Dockerfile), [frontend/.dockerignore](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/.dockerignore), [frontend/nginx.conf](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/nginx.conf), [docker-compose.yml](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docker-compose.yml), [docker-compose.staging.yml](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docker-compose.staging.yml), [infra/nginx/staging.conf](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/infra/nginx/staging.conf), and [.github/workflows/ci.yml](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/.github/workflows/ci.yml):

- **Tracked Secrets Check:** `git ls-files` matched only sanitized `*.example` templates (`.env.example`, `backend/.env.example`, `backend/.env.staging.example`, `frontend/.env.example`); zero `.env` files, `.venv/`, `node_modules/`, dumps, or keys are tracked or entered Docker build contexts (`backend/.dockerignore`, `frontend/.dockerignore` verified).
- **Demonstrated Issues Found & Fixed During Audit and Runtime Testing:**
  1. **Non-root Nginx PID Path Bug ([frontend/Dockerfile](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/Dockerfile)):** `nginx:1.27-alpine` uses `pid /run/nginx.pid;` in `/etc/nginx/nginx.conf` rather than `/var/run/nginx.pid`, causing standalone non-root container verification (`nginx -t` as `USER nginx`) to fail with `open() "/run/nginx.pid" failed (13: Permission denied)`. Updated `sed` pattern to `-E 's|(/var)?/run/nginx\.pid|/var/run/nginx/nginx.pid|'` -> `nginx -t` subsequently passed.
  2. **Dynamic Upstream DNS & Edge XFF Sanitization ([frontend/nginx.conf](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/nginx.conf)):**
     - Added `resolver 127.0.0.11 valid=10s ipv6=off;` + variable `$backend_upstream` for `proxy_pass` so Nginx re-resolves `backend` dynamically across container restarts and does not abort startup on transient upstream absence.
     - Overwrote `proxy_set_header X-Forwarded-For $remote_addr;` so client-supplied spoof headers are discarded cleanly at the container edge proxy.
     - Repeated `add_header Referrer-Policy "strict-origin-when-cross-origin" always;` inside `/assets/`, `= /index.html`, and `/` location blocks so location-level cache headers do not drop server-level security headers.
  3. **CI Trigger & Artifact Capture ([.github/workflows/ci.yml](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/.github/workflows/ci.yml)):**
     - Expanded `push`/`pull_request` branch triggers to `[main, master]` (matching local `master` branch) plus `workflow_dispatch:`.
     - Added Docker build log + `docker image inspect` output capture uploaded via SHA-pinned `actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02 # v4` (commit SHA verified via GitHub REST API).

---

## 2. Trusted CI / Docker Host Execution & Build Results

- **GitHub Remote CI Status:** No Git remote (`git remote -v` empty) or `gh` CLI is configured; pushing without explicit user approval is prohibited. Workflow YAML validated locally (`CI_JOBS: ['backend-and-infra-tests', 'frontend-audit-and-build', 'docker-validation']`, triggers `['push', 'pull_request', 'workflow_dispatch']`), with remote GitHub Actions execution **Implemented but unverified externally**.
- **Trusted Ubuntu `26.04` Linux Docker Engine (`29.1.3`) TLS Verification:** Verified direct Docker Hub OAuth/TLS handshake (`https://auth.docker.io/token` -> `AUTH_TLS_HTTP=200 VERIFY=0`, zero TLS bypass).

### Backend Image Build (`mandimitra-backend:ci`) — **PASSED**
- **Identifier:** `sha256:59b17bbf7de1066d75ff0e7a7996f47df838170ec078873f45b843e7a4d207ed` (`Size=80364786`, base `python:3.12-slim`)
- **Runtime Inspections:**
  - `id`: `uid=10001(appuser) gid=10001(appgroup)` (non-root)
  - `python --version`: `Python 3.12.16`
  - `python -m pip check`: `No broken requirements found.`
  - Context exclusions confirmed inside `/app`: `.venv`, `tests/`, and `.env` absent (`NO_VENV_OK`, `NO_TESTS_OK`, `NO_ENV_OK`).
  - Startup command: conditional `--proxy-headers --forwarded-allow-ips "${TRUSTED_PROXY_CIDRS}"` vs `--no-proxy-headers` without `--reload`.

### Frontend Image Build (`mandimitra-frontend:ci`) — **PASSED**
- **Identifier:** `sha256:8a05d5685f9f4a87572eaaa30f509e1be27c99afcee3dd181b7823f0a1067b4e` (`Size=21601208`, multi-stage `node:22-alpine` -> `nginx:1.27-alpine`)
- **Runtime Inspections:**
  - `id`: `uid=101(nginx) gid=101(nginx)` (non-root)
  - `nginx -v`: `nginx/1.27.5`
  - `nginx -t`: `configuration file /etc/nginx/nginx.conf test is successful`
  - Context exclusions confirmed: `node_modules` and `.env` absent (`NO_NODE_MODULES_OK`, `NO_FRONTEND_ENV_OK`).
  - Frontend audit & build gate (`npm audit`: `0` vulnerabilities, `npm run typecheck`: `0`, `npm run build`: `2081 modules`, `9.26s`).

---

## 3. Development Compose Runtime Smoke Test (`docker-compose.yml`) — **PASSED**

Executed `docker compose -f docker-compose.yml up -d --build` on the Ubuntu Linux Docker host:

1. **Container Health & Image State:** All 4 containers (`mandimitra-postgres` `postgres:16-alpine`, `mandimitra-redis` `redis:7.4-alpine`, `mandimitra-backend` `agritech-backend`, `mandimitra-frontend` `agritech-frontend`) reached `(healthy)` cleanly.
2. **Alembic Migration:** `alembic upgrade head` applied `20261204_0001` through `20261204_0007`, and `alembic current` confirmed **`20261204_0007 (head)`**.
3. **Health, Readiness & Reverse Proxy Probes:**
   - `GET http://127.0.0.1:8000/api/v1/health/live` -> `200 {"status":"ok","version":"0.1.0"}`
   - `GET http://127.0.0.1:8000/api/v1/health/ready` -> `200 {"status":"ready","database":"connected","redis":"connected","rate_limit_backend":"redis","environment":"development","version":"0.1.0"}`
   - `GET http://127.0.0.1:8080/api/v1/health/ready` (Nginx proxy) -> `200 ready`
   - `GET http://127.0.0.1:8080/` & `/unknown-spa-route` -> `200 OK`, `Cache-Control: no-cache, no-store, must-revalidate`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`
   - `GET http://127.0.0.1:8080/assets/index-CAaxTIQX.js` -> `200 OK`, `Cache-Control: public, max-age=31536000, immutable`
4. **Authenticated API Through Proxy:** Signed in as seeded test Admin (`9800000001`) via `POST http://127.0.0.1:8080/api/v1/auth/login`; `GET /api/v1/auth/me` and `GET /api/v1/admin/metrics` returned `200` (`database_connected: true`, `redis_status: "connected"`).
5. **Container Restart & Reconnect Resilience:**
   - `docker compose restart backend`: Nginx frontend immediately remained up (`HTTP 200`), and `/api/v1/health/ready` through Nginx recovered `HTTP 200` within `5s` (`BACKEND_READY_AGAIN_TICK=5`).
   - `docker compose restart postgres redis`: backend reconnected cleanly and `/api/v1/health/ready` through Nginx recovered `HTTP 200` within `2s` (`READY_AFTER_PG_REDIS_RESTART_TICK=2`).
6. **Log Hygiene:** Scanned `docker compose logs --no-color` — `0` leaked credentials, JWT secrets, or DB passwords (`NO_SECRET_LEAKS_IN_LOGS`).

---

## 4. Staging Compose Isolation & Security Verification (`docker-compose.staging.yml`) — **PASSED**

Using ephemeral runtime-only test credentials injected in shell memory (never written to `.env` or repo):

- **Fail-Closed Secret Enforcement:** `docker compose -f docker-compose.staging.yml config -q` without secrets exited `1` (`required variable POSTGRES_PASSWORD is missing a value`).
- **Config Guard Validation Inside Built Image:**
  - `APP_ENV=staging` with default dev JWT secret -> `REJECTED_AS_EXPECTED` (`ValidationError`).
  - `APP_ENV=production` with default DB password `mandimitra_dev_only` -> `REJECTED_AS_EXPECTED` (`ValidationError`).
  - `APP_ENV=staging` with `PAYMENT_MODE=live` & `PAYMENT_ALLOW_LIVE=true` -> `REJECTED_AS_EXPECTED` (`ValidationError`).
  - `APP_ENV=production` FastAPI docs check -> `PROD_DOCS_URL: None REDOC_URL: None OPENAPI_URL: None`.
- **Live Staging Compose Stack Execution (`docker compose -f docker-compose.staging.yml up -d --build`):**
  - `backend_migrate-1` executed `alembic upgrade head` (`20261204_0001` -> `20261204_0007`) and exited `0` strictly before `backend-1` booted.
  - Host port bindings verified: `PORT_BINDING[postgres]=:0` (none), `PORT_BINDING[redis]=:0` (none), `PORT_BINDING[backend]=:0` (none), `PORT_BINDING[frontend]=0.0.0.0:8080`.
  - Backend logged JSON telemetry (`"level":"INFO","logger":"mandimitra","message":"Starting MandiMitra API in 'staging' environment (rate_limiter=redis, payment_mode=test, log_format=json)"`), internal `/api/v1/health/live` & `/api/v1/health/ready` returned `200`, and Nginx proxy `http://127.0.0.1:8080/api/v1/health/ready` returned `200 ready`.
  - Scanned staging logs (`NO_STAGING_SECRET_LEAKS`) and tore down staging stack + volumes cleanly.
- **Staging TLS Nginx Config & XFF Spoofing:**
  - Sending `X-Forwarded-For: 8.8.8.8, 1.2.3.4` to container proxy `8080` produced zero occurrences of `8.8.8.8` / `1.2.3.4` in backend logs (`SPOOFED_XFF_STRIPPED_AT_NGINX_OK`).
  - Tested [infra/nginx/staging.conf](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/infra/nginx/staging.conf) inside `nginx:1.27-alpine` with temporary self-signed certs (`nginx -t` passed). Real ACME/certbot public domain HTTPS handshake remains **Deferred**.

---

## 5. Four-Role Browser Regression Against Live Containerized Compose (`4d242c1e-26f0-4f91-836d-d814d92d0642`) — **PASSED**

Verified via Windows Chromium directly against containerized `http://127.0.0.1:8080/` (`visited_origins: http://127.0.0.1:8080`, `blocked_origins: none`):

- **Public & Route Guards:** `/` rendered cleanly; `/admin/dashboard` redirected to `/login` when signed out; `/unknown-compose-route` showed 404 and `Return to Home` returned to `/`.
- **Admin (`9800000001`):** `/admin/dashboard` loaded live PostgreSQL KPIs cleanly via Nginx proxy; language switching **English -> हिन्दी -> मराठी -> English** updated headings (`Admin Control Center` -> `एडमिन नियंत्रण केंद्र` -> `अॅडमिन नियंत्रण केंद्र`); `RoleGuard` blocked `/farmer/dashboard`; zero overflow at `1280x800` and `375x812`.
- **Farmer (`9681111041`):** `/farmer/dashboard` loaded cleanly; `RoleGuard` blocked `/admin/dashboard`.
- **Buyer (`9681111055`):** `/buyer/dashboard` and `/buyer/marketplace` loaded cleanly; `375x812` zero overflow; `RoleGuard` blocked `/transporter/dashboard`.
- **Transporter (`9811223344`):** `/transporter/dashboard` and `/transporter/deliveries` loaded cleanly; `375x812` zero overflow (`final_step_29.png`); `RoleGuard` blocked `/admin/dashboard`.
- **Errors:** **`0` console errors**, **`0` uncaught page errors**, **`0` HTTP `>= 400` API responses**. All temporary Compose stacks, volumes, and WSL2 daemons were cleanly stopped afterward (`0` running background tasks).

---

## 6. Final Itemized Classification

| Item | Classification |
| :--- | :--- |
| Pre-CI repository audit, `.dockerignore` exclusions, non-root PID fix, Nginx DNS/XFF hardening | **Implemented and tested** |
| Production image builds (`mandimitra-backend:ci` & `mandimitra-frontend:ci`) on Ubuntu Docker Engine `29.1.3` | **Implemented and tested** |
| Development Compose runtime (`postgres`, `redis:7.4-alpine`, `backend`, `frontend`), migrations, proxy & restarts | **Implemented and tested** |
| Staging Compose network isolation, pre-boot `backend_migrate`, secret guards, `nginx -t` on `staging.conf` | **Implemented and tested** |
| Backend/frontend security checks & 4-role Chromium E2E against live containerized stack (`:8080`) | **Implemented and tested** |
| Remote GitHub Actions execution (`.github/workflows/ci.yml` SHA-pinned, YAML-validated) | **Implemented but unverified externally** *(No Git remote configured / awaiting manual push authorization)* |
| Real Let's Encrypt certbot TLS certificates & live public HTTPS handshake (`staging.conf`) | **Deferred** *(Pending staging/production domain & DNS provisioning)* |
| Windows Docker Desktop proxy VM (`http.docker.internal:3128` MITM CA) | **Blocked by external infrastructure** *(Workaround never used TLS bypass; verified on clean Linux Docker Engine instead)* |
