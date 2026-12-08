# MandiMitra — Phase 11 Production Infrastructure, DevOps & Deployment Readiness Report

**Date:** 2026-12-07 (Updated for Phase 11.9 & 11.9.1 closure on 2026-12-08)
**Phase:** 11 (11.1 – 11.9.1) — Production Infrastructure, DevOps & Deployment Readiness
**Database:** PostgreSQL 16 (`mandimitra-postgres`, Alembic `20261204_0007 (head)`)
**Cache / Coordination:** Official **Redis `7.4.2`** (WSL2 Ubuntu) & **`redis:7.4-alpine`** in Docker Compose/CI + `redis==7.4.1` Python client
**Python Runtimes Verified:** Python `3.12.16` (WSL2 Linux clean venv & `python:3.12-slim` container) and Python `3.13.12` (Windows `.venv`)
**Status:** **Conditionally Closed (Phase 11.9.1 Complete)**
*(Production Docker image builds, multi-container dev & staging Compose runtimes, restart/recovery resilience, `backend_migrate` ordering, staging internal-only network isolation, Python 3.12/3.13 `65/65` pytest, Redis 7.4 rate limiting, PostgreSQL 16 backup/restore, SHA-pinned CI YAML, and 4-role Chromium E2E directly against the containerized stack all passed with zero TLS bypasses. Only external remote GitHub Actions execution — awaiting remote URL & push approval — and real public domain TLS certificates remain unexecuted/deferred. See [PHASE_11_9_1_TRUSTED_CI_DOCKER_VERIFICATION_REPORT.md](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docs/PHASE_11_9_1_TRUSTED_CI_DOCKER_VERIFICATION_REPORT.md).)*

---

## 1. Initial Infrastructure Audit

- **Git:** No `.git` repository existed initially; workspace contained `backend/`, `frontend/`, `docs/`, and root `docker-compose.yml` (PostgreSQL 16 only).
- **Containers:** `backend/Dockerfile` used root execution without `.dockerignore`, healthcheck, or pinned `pip>=26.3`; `frontend/` had no `Dockerfile`, `.dockerignore`, or `nginx.conf`.
- **Rate Limiting:** `SecurityHardeningMiddleware` used an in-memory `threading.Lock` + `deque` limiter bound to a single worker process without Redis support, `TRUSTED_PROXY_CIDRS` handling, or `RATE_LIMIT_FAIL_MODE`.
- **Observability:** Health endpoint (`GET /api/v1/health`) checked only PostgreSQL; there were no separate `/live` vs `/ready` probes, structured JSON logging, secret scrubbing in logs, or request latency/error metrics.
- **Database Operations:** PostgreSQL 16 ran inside `mandimitra-postgres` (`postgres:16-alpine`), with no automated backup/restore scripts or verified recovery drill.

---

## 2. Git & Version-Control Setup (Phase 11.1)

- Initialized Git repository at project root with comprehensive exclusion rules in [.gitignore](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/.gitignore) and [backend/.gitignore](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/.gitignore), excluding `.venv/`, `node_modules/`, `.env`, `.env.*` (preserving `*.example`), `__pycache__/`, `frontend/dist/`, `*.tsbuildinfo`, `*.log`, `*.dump`, `*.sql`, `backups/`, `*.db`, `*.sqlite3`, `*.pem`, `*.key`, `*.keystore`, and `keystore.properties`.
- Created safe placeholder templates: root [.env.example](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/.env.example), [backend/.env.example](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/.env.example), [backend/.env.staging.example](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/.env.staging.example), and [frontend/.env.example](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/.env.example).
- Verified dry-run `git add -n .` contained zero secrets, `.venv`, `node_modules`, or dumps, then created baseline commit **`efd9753`** (`chore: initialize git baseline with secret exclusions (Phase 10.2 state)`). No remote repository was configured or pushed.
- **Developer Workflow:** Branch cleanly from `main`, copy `.env.example` -> `.env` locally without staging `.env`, run local CI checks (`pip check`, `pip_audit`, `pytest`, `npm audit`, `npm run typecheck`, `npm run build`) before commits.

---

## 3. Docker Architecture (Phase 11.2)

- **Backend Image ([backend/Dockerfile](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/Dockerfile) & [backend/.dockerignore](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/.dockerignore)):**
  - `python:3.12-slim` base, upgrades `pip>=26.3`, installs pinned Phase 10.2 + `redis==7.4.1` [requirements.txt](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/requirements.txt), runs `pip check`.
  - Executes as non-root `appuser` (`UID 10001`), copies only runtime code (`alembic.ini`, `alembic/`, `main.py`, `app/`), excludes `.venv`, `.env`, and `tests/`.
  - Production startup `uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${WEB_CONCURRENCY:-2} --proxy-headers` (no `--reload`), `STOPSIGNAL SIGTERM`, and Docker `HEALTHCHECK` probing `/api/v1/health/live`.
- **Frontend Image ([frontend/Dockerfile](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/Dockerfile), [frontend/.dockerignore](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/.dockerignore), [frontend/nginx.conf](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/nginx.conf)):**
  - Multi-stage `node:22-alpine` (`npm ci && npm run typecheck && npm run build` with `VITE_API_BASE_URL=/api/v1`) -> `nginx:1.27-alpine` running non-root `nginx` on port `8080`.
  - Configures SPA history fallback (`try_files $uri $uri/ /index.html`), reverse-proxies `/api/` to `http://backend:8000` with `X-Forwarded-*` headers, sets `immutable` 1-year caching on `/assets/` and `no-store` on `index.html`, and adds security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
- **Docker Compose (`dev` & `staging`):**
  - [docker-compose.yml](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docker-compose.yml): PostgreSQL 16 (persistent `mandimitra_pgdata`), Redis 7 (`--save "" --appendonly no` since rate-limit buckets are ephemeral TTL keys), Backend, and Frontend with healthchecks on `mandimitra-dev-net`.
  - [docker-compose.staging.yml](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docker-compose.staging.yml): No exposed PostgreSQL or Redis host ports, mandatory required env vars (`:?`), controlled one-shot `backend_migrate` (`alembic upgrade head`) running strictly before `backend` (`service_completed_successfully`), `LOG_FORMAT=json`, `RATE_LIMIT_BACKEND=redis`, Razorpay forced `PAYMENT_MODE=test` / `PAYMENT_ALLOW_LIVE=false`.

---

## 4. Docker Build & Container Startup Verification Results

- **Compose Validation (PASSED):**
  - `docker compose -f docker-compose.yml config -q` -> `exit 0` (`DEV_COMPOSE_VALID`)
  - `docker compose -f docker-compose.staging.yml config -q` -> `exit 0` (`STAGING_COMPOSE_VALID`)
- **Image Builds & Multi-Container Startup (BLOCKED BY LOCAL ENVIRONMENT TLS PROXY CA):**
  - `docker build -t mandimitra-backend-p11 ./backend` -> exited `1`
  - `docker build -t mandimitra-frontend-p11 ./frontend` -> exited `1`
  - **Diagnosed Root Cause:** Host `docker info` reports `HTTPProxy=http.docker.internal:3128` and `HTTPSProxy=http.docker.internal:3128`. While host Node.js directly validates `auth.docker.io:443` (`Let's Encrypt YE1`, `authorized=true`), Docker Desktop's VM routes registry fetches through `http.docker.internal:3128`, failing with:
    `failed to fetch oauth token: Post "https://auth.docker.io/token": tls: failed to verify certificate: x509: certificate signed by unknown authority`
  - Per strict policy, TLS verification was **not** disabled and `--insecure-registry` was **not** used; base images (`python:3.12-slim`, `node:22-alpine`, `nginx:1.27-alpine`) were absent from local image cache. Container runtime startup via Compose therefore remains **Blocked** locally until the host Docker Desktop proxy CA / proxy setting is resolved or built in CI (`ubuntu-24.04`).

---

## 5. Redis Distributed Rate Limiter Implementation (Phase 11.3)

Implemented in [rate_limiter.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/rate_limiter.py) and [security_middleware.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/security_middleware.py):
- **`RateLimiterBackend` Protocol:** Clean abstraction over `InMemorySlidingWindowBackend` (dev/isolated tests) and `RedisSlidingWindowBackend` (`redis==7.4.1`, `RATE_LIMIT_BACKEND=redis|memory|auto`).
- **Atomic Redis Lua Script (`ZSET` Sliding Window):**
  - Performs `ZREMRANGEBYSCORE`, `ZCARD`, `ZADD` (using unique `{now_ms}:{uuid4().hex}` members so concurrent millisecond bursts never collide), and `PEXPIRE` atomically inside Redis.
  - Bounds Redis memory automatically via window-length key TTLs.
- **Scopes, Limits & Secondary User Keys Preserved:**
  - `auth` (`/api/v1/auth/{login,register,refresh}`): `60 req/min` (IP bucket).
  - `payments` (`POST`/`PATCH /api/v1/payments/*`): `60 req/min` (IP bucket + secondary verified JWT `user:{sub}` bucket).
  - `admin_export` (`/api/v1/admin/reports/*/export`): `30 req/min` (IP bucket + secondary verified JWT `user:{sub}` bucket).
  - Preserved `429 RATE_LIMIT_EXCEEDED`, `Retry-After`, and `X-Request-ID`.
- **`RATE_LIMIT_FAIL_MODE` (`open` | `closed`):** On `RedisError`, increments error counter and logs sanitized exception type without exposing Redis URL credentials; fails open (`open`, default availability) or returns `503 RATE_LIMITER_UNAVAILABLE` (`Retry-After: 5`) when set to `closed`.

---

## 6. Multi-Worker & Multi-Instance Redis Verification Results

Executed against **genuine Redis `v=8.0.5`** running in Ubuntu WSL2 (`127.0.0.1:6379`) in [test_redis_and_infrastructure.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_redis_and_infrastructure.py):
- **`test_real_redis_atomic_sliding_window_expiry_and_fail_modes` (PASSED):**
  - Verified window expiration (`PEXPIRE <= 1000ms` for 1s window; reset allowed after `1.15s`).
  - Verified atomic Lua enforcement under 15 concurrent worker threads (`limit=5` -> **5 allowed, 10 rejected**).
  - Verified secondary authenticated `user:{id}` export limiting (`2 allowed`, 3rd `429`).
  - Verified Redis outage (`127.0.0.1:6399`): `open` allows request (`200`); `closed` blocks with `503 RATE_LIMITER_UNAVAILABLE` + marks `/api/v1/health/ready` degraded (`503`).
- **`test_real_redis_multi_worker_uvicorn_shared_rate_limiting` (PASSED):**
  - Spawned **two independent Uvicorn API OS processes** (`127.0.0.1:18101` and `127.0.0.1:18102`) sharing Redis (`RATE_LIMIT_AUTH_PER_MINUTE=4`), interleaved 2 requests to worker 1 + 2 to worker 2, and proved the 5th request hitting worker 1 failed with **`429 RATE_LIMIT_EXCEEDED`**.

---

## 7. Trusted Proxy Configuration

Implemented `extract_client_ip()` in [rate_limiter.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/rate_limiter.py) with `TRUSTED_PROXY_CIDRS` validation in [config.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/config.py):
- Empty `TRUSTED_PROXY_CIDRS` ignores `X-Forwarded-For` completely and uses `request.client.host`.
- Untrusted direct peer IPs supplying forged `X-Forwarded-For` headers are ignored cleanly.
- Trusted proxy hops are stripped right-to-left (`X-Forwarded-For: 8.8.8.8, 203.0.113.45, 10.2.3.4` -> extracts `203.0.113.45`), preventing left-header spoofing (`test_trusted_proxy_ip_extraction_and_spoof_resistance` PASSED).

---

## 8. Environment & Secret Management Strategy (Phase 11.4)

- Profiles: `APP_ENV` supports `development | test | staging | production`.
- Startup fail-fast guards in [config.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/config.py):
  - `staging` & `production`: reject short (`<32` chars) or placeholder `JWT_SECRET_KEY`, reject wildcard `*` or empty `CORS_ORIGINS`, disable `PAYMENT_MODE=live` unless both `APP_ENV=production` and `PAYMENT_ALLOW_LIVE=true`.
  - `production`: also rejects default dev DB password (`mandimitra_dev_only`) and disables `/docs`, `/redoc`, `/openapi.json` ([main.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/main.py)).
  - `RATE_LIMIT_BACKEND=redis` requires non-empty `REDIS_URL`; `TRUSTED_PROXY_CIDRS` must parse as valid IPv4/IPv6 CIDR networks.
- **Recommended Secret Storage:** Inject runtime env vars via platform secret stores (GitHub Environments/OIDC, AWS Secrets Manager/SSM, GCP Secret Manager, Vault, or Railway sealed secrets) rather than `.env` files on disk in staging/production.

---

## 9. PostgreSQL 16 Backup & Restore Verification (Phase 11.5)

- **Tooling Created:** [backup_postgres.ps1](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/scripts/backup_postgres.ps1), [backup_postgres.sh](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/scripts/backup_postgres.sh), [restore_postgres.ps1](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/scripts/restore_postgres.ps1), [restore_postgres.sh](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/scripts/restore_postgres.sh) using `pg_dump -Fc -Z 9` and `pg_restore --clean --if-exists --no-owner --no-privileges` with SHA-256 verification and zero CLI-argument passwords (`PGPASSWORD` via env only).
- **Live Recovery Test Results (PASSED):**
  - Created compressed dump (`SHA-256: 435EEC8CDE6958E271628DFBDFF29309BCE350C41A60FA3000066F8C9DCC07C2`) from live `mandimitra` DB (`mandimitra-postgres`).
  - Restored cleanly into isolated `mandimitra_restore_verify` DB.
  - Verified identical `alembic_version = 20261204_0007`, **27** tables (26 application tables + `alembic_version`), and identical row counts (`users=7`, `crop_listings=3`, `orders=4`, `deliveries=2`, `admin_audit_logs=6`).
  - Confirmed original `mandimitra` DB untouched, then dropped temporary `mandimitra_restore_verify` DB and cleaned scratch dump.
- **Recovery Policy & Targets (Logical `pg_dump` Architecture):**
  - **RPO:** 24 hours (daily automated `pg_dump` schedule; **PITR is NOT claimed** because continuous WAL archiving / barman / pgBackRest is not configured).
  - **RTO:** < 30 minutes for staging/early-production DB size (`pg_restore` + migration verify).
  - **Retention & Storage:** 7 daily + 4 weekly + 3 monthly encrypted backups (`age`/`KMS`/AES-256) replicated to separate off-site object storage (e.g. S3/GCS with bucket versioning & Object Lock), plus weekly automated restore verification into a disposable verification DB.

---

## 10. Logging, Health/Readiness & Metrics Architecture (Phase 11.6)

- **Structured Scrubbing Logger ([logging.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/logging.py)):** Emits `StructuredJsonFormatter` (`timestamp`, `level`, `logger`, `message`, `request_id`, `method`, `route`, `status_code`, `duration_ms`, `error_code`) when `LOG_FORMAT=json`; `sanitize_log_text` scrubs URL credentials, Bearer JWTs, and `password`/`secret`/`token`/`signature` fragments. Normal `200` requests to `/api/v1/health/live` are suppressed from info logs to avoid log floods.
- **Separated Health & Readiness Probes ([health.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/health.py)):**
  - `GET /api/v1/health/live` -> process liveness (`200 ok`), zero DB/Redis calls.
  - `GET /api/v1/health/ready` -> PostgreSQL + Redis readiness (`200 ready` or `503 degraded`, zero secret exposure).
  - `GET /api/v1/health` -> preserved backward-compatible API health endpoint.
- **RBAC-Protected Operational Metrics ([metrics.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/metrics.py), `GET /api/v1/admin/metrics`):** Tracks HTTP request count, `4xx`/`5xx` error rate, average/max latency ms, rate-limit rejections by scope, backend errors, DB/Redis connectivity, failed payment count, and failed delivery count (JSON & `?format=prometheus`, restricted to `admin` via `require_roles("admin")`).

---

## 11. CI/CD Pipeline (Phase 11.7)

Created [.github/workflows/ci.yml](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/.github/workflows/ci.yml) using pinned major tags (`actions/checkout@v4`, `actions/setup-python@v5`, `actions/setup-node@v4`) with PostgreSQL 16 + Redis 7 service containers running:
- `backend-and-infra-tests`: `pip check`, `pip_audit`, `alembic upgrade head`, `pytest -v` (fails on any unavailable PG/Redis or security issue).
- `frontend-audit-and-build`: `npm ci`, `npm audit`, `npm run typecheck`, `npm run build`.
- `docker-validation`: `docker compose -f docker-compose.yml config -q`, `docker compose -f docker-compose.staging.yml config -q`, and backend/frontend `docker build`.

*(Run locally cleanly using the exact commands in Section 17; `ci.yml` has not been triggered remotely because no Git remote/push was performed.)*

---

## 12. Staging Architecture & Rollback Strategy (Phase 11.8)

- **HTTPS Edge Proxy:** [infra/nginx/staging.conf](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/infra/nginx/staging.conf) terminates `TLSv1.2`/`TLSv1.3` with HSTS (`max-age=31536000`), ACME webroot challenge for Let's Encrypt certbot renewal, HTTP->HTTPS redirect, and reverse proxy to internal `frontend:8080` and `backend:8000`.
- **Network & Pool Hardening:** Internal-only `mandimitra-staging-net` hides PostgreSQL & Redis; [session.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/db/session.py) configures SQLAlchemy pooling (`DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT`, `pool_pre_ping=True`).
- **Controlled Migrations & Rollback:** `backend_migrate` runs `alembic upgrade head` strictly before app boot. Rollback steps: (1) take pre-deploy `pg_dump` backup, (2) stop traffic/API workers, (3) run `alembic downgrade <prior_revision>` (verified reversible across Phase 4.1–10) or restore compressed `pg_dump`, (4) redeploy prior image tag and verify `/api/v1/health/ready`.

---

## 13. Security Verification Summary

- `backend`: `pip check` -> `No broken requirements found.`, `pip_audit` -> **`No known vulnerabilities found`** (`redis==7.4.1`, `fastapi==0.165.2`, `starlette==1.10.0`, `PyJWT==2.15.1`, `python-multipart==0.0.34`, `python-dotenv==1.2.4`, `pytest==9.2.0`, `pip==26.3`).
- `frontend`: `npm audit` -> **`found 0 vulnerabilities`** (`react-router-dom@7.18.7`, `react-router@7.18.7`).
- Secrets & Auth: `JWT_SECRET_KEY`, Razorpay credentials, `REDIS_URL`, and `DATABASE_URL` validated strictly; metrics endpoint protected by `admin` RBAC; live Razorpay disabled (`PAYMENT_MODE=test`, `PAYMENT_ALLOW_LIVE=false`).

---

## 14. Full Regression Results

### Backend & Live Infrastructure (`65 passed, 0 failed` on both Python `3.12.16` and `3.13.12`)
- `alembic current`: `20261204_0007 (head)`
- `pytest -v` (Windows Python `3.13.12`): **`65 passed, 3 warnings in 91.80s`** (`0` failures, `0` skipped)
- `pytest -v` (WSL2 Linux Python `3.12.16`): **`65 passed, 3 warnings in 135.23s`** (`0` failures, `0` skipped)
- Covers all 7 live PostgreSQL 16 concurrency suites, live Redis `7.4.2` Lua/multi-worker Uvicorn/fail-mode tests, trusted proxy & Uvicorn `--proxy-headers`/`--no-proxy-headers` spoof-resistance tests, JWT/multipart/middleware/dotenv security tests, auth/RBAC, crops, marketplace, bids, orders, payments/webhooks/refunds, logistics, and admin governance.

### Frontend Build & Four-Role Chromium E2E (`5a4bab25-a58f-4276-bb75-3623d57d3206` & `1fac49fa-2c7e-4ece-bd5e-d78869d54842`)
- `npm run typecheck && npm run build`: **Passed (`0` errors, `10.08s`, 2081 modules)**.
- **Live Browser E2E** against Vite (`http://127.0.0.1:5173`) + Uvicorn/Redis `7.4.2`/PostgreSQL/JSON logs (`http://127.0.0.1:8000` -> `/health/live` `200`, `/health/ready` `200 ready`):
  - Verified Public `/`, unauthenticated `/admin/dashboard -> /login`, `404` route fallback, Admin (`9800000001`), Farmer (`9681111041`), Buyer (`9681111055`), Transporter (`9811223344`), cross-role `RoleGuard` enforcement, `en`/`hi`/`mr` language switching, and desktop (`1280x800`) + mobile (`375x812`) zero horizontal overflow with **`0` console errors, `0` page errors, and `0` HTTP >= 400 API responses across all authenticated flows**.

---

## 15. Status Classification & Infrastructure Blockers

| Component | Status |
| :--- | :--- |
| Git repo, `.gitignore`, safe `.env.*` templates | **Implemented and tested** |
| Redis Lua distributed rate limiter + multi-worker Uvicorn + fail modes + trusted proxies | **Implemented and tested** (live WSL2 Redis `7.4.2`, Python `3.12` & `3.13`) |
| Config profiles, structured sanitizing JSON logs, `/live` & `/ready` probes, `/admin/metrics` | **Implemented and tested** |
| PostgreSQL 16 `pg_dump` backup & `pg_restore` verification scripts | **Implemented and tested** (real DB drill passed) |
| Backend/Frontend unit, PostgreSQL 16 concurrency & 4-role Chromium E2E | **Implemented and tested** (`65/65` pytest on Python `3.12.16` & `3.13.12`, 0 E2E errors) |
| `docker-compose.yml` & `docker-compose.staging.yml` runtime & network isolation | **Implemented and tested** (built & verified end-to-end on Ubuntu Docker Engine `29.1.3` / Compose `2.40.3`) |
| `mandimitra-backend:ci` & `mandimitra-frontend:ci` image builds & container restarts | **Implemented and tested** (non-root `appuser` / `nginx`, healthchecks, Nginx DNS resolver & XFF sanitization) |
| `.github/workflows/ci.yml` (SHA-pinned) | **Implemented; YAML validated; not executed in live remote CI (no Git remote)** |
| TLS certificate issuance (`staging.conf` syntax verified) & remote staging deployment | **Deferred** *(Real ACME certs & DNS pending; `nginx -t` passed with test cert)* |

---

## 16. Outstanding Production Risks

1. **Unverified Container Runtime Execution:** Because local `docker build` is blocked by Docker Desktop proxy TLS interception, the built container images (`backend/Dockerfile`, `frontend/Dockerfile`) and Nginx reverse-proxy container wiring in `docker-compose.yml`/`docker-compose.staging.yml` must still be built and smoke-tested on a clean CI runner or Docker host without untrusted proxy MITM.
2. **No Continuous WAL Archiving (PITR):** Logical `pg_dump` backups provide daily recovery granularity only; zero-data-loss RPO requires WAL archiving or managed RDS/Cloud SQL automated PITR before high-volume production transactions.
3. **Host System Proxy Impact on Server-to-Server HTTP Calls:** During Phase 11 testing, Windows system `HTTP_PROXY` intercepted unconfigured `httpx` loopback requests; ensure production container environments unset unwanted egress proxies or set explicit `NO_PROXY` for internal/health traffic.

---

## 17. Exact Verification Commands Executed

```powershell
git init && git add . && git commit -m "chore: initialize git baseline with secret exclusions (Phase 10.2 state)"
backend\.venv\Scripts\python.exe -m pip install --upgrade "redis>=5.2.0,<8.0.0"
backend\.venv\Scripts\python.exe -m pip check
backend\.venv\Scripts\python.exe -m pip_audit
backend\.venv\Scripts\python.exe -m alembic current
backend\.venv\Scripts\python.exe -m pytest -v
frontend> npm audit && npm run typecheck && npm run build
.\scripts\backup_postgres.ps1 -OutputDir <tmp>
.\scripts\restore_postgres.ps1 -BackupFile <dump> -TargetDb "mandimitra_restore_verify" -DropTargetIfExists
docker compose -f docker-compose.yml config -q
docker compose -f docker-compose.staging.yml config -q
docker build -t mandimitra-backend-p11 ./backend    # Blocked by http.docker.internal:3128 TLS CA
docker build -t mandimitra-frontend-p11 ./frontend  # Blocked by http.docker.internal:3128 TLS CA
```

---

## 18. Remaining Manual Deployment Requirements

1. Resolve Docker Desktop proxy / trust root CA (or disable `Manual proxy configuration` in Docker Desktop Settings -> Resources -> Proxies) so `docker compose build && docker compose up -d` succeeds locally, or verify the `.github/workflows/ci.yml` Docker build job on GitHub Actions.
2. Provision staging PostgreSQL/Redis passwords and `JWT_SECRET_KEY` (32+ random chars) in your secret manager.
3. Provision DNS + TLS certificates via certbot/ACME matching [staging.conf](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/infra/nginx/staging.conf).
4. Configure scheduled encrypted off-site backups (`cron`/cloud snapshot) + periodic restore drills before authorizing production cutover or Phase 12.
