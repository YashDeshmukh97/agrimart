# AGRIMART — FINAL PRE-COMMIT PROJECT AUDIT, REBRANDING & WINDOWS LAUNCHER REPORT

**Product Name:** Agrimart *(formerly MandiMitra)*
**Version (`VERSION`):** `0.1.0`
**Audit Date:** 2026-12-08
**Branch / Baseline Commit:** `master` @ `efd9753` (`chore: initialize git baseline with secret exclusions (Phase 10.2 state)`)
**Scope:** Pre-commit functional, security, infrastructure, and regression audit; MandiMitra-to-Agrimart rebranding; updateable Windows PowerShell launcher implementation and verification.
**Pre-Commit Gate Status:** **READY FOR HUMAN REVIEW BEFORE COMMIT** *(0 failures; 1 documented local Windows Docker Desktop TLS-proxy build block mitigated and verified via Ubuntu 26.04 / Linux Docker Engine 29.1.3).*

---

## Status Legend

- `PASS`: Executed cleanly and verified against observed output.
- `FAIL`: Executed and observed an assertion or runtime failure.
- `BLOCKED`: Prevented by an external environment/infrastructure constraint without bypassing security rules.
- `NOT TESTED`: Not executed in this session.
- `DEFERRED`: Explicitly out of scope for pre-commit baseline (e.g., Phase 12 / cloud deployment / live payments).

---

## 1. Original Git State

Recorded immediately prior to pre-commit rebranding and launcher implementation:

- **Branch:** `* master`
- **Latest Commit:** `efd9753 chore: initialize git baseline with secret exclusions (Phase 10.2 state)`
- **Git Remotes (`git remote -v`):** None configured (empty)
- **Tracked Secret Hygiene Check:** Zero tracked `.env`, `.venv`, `node_modules`, database `.dump` files, or private keys; only `*.example` environment templates were tracked.
- **Pre-existing Uncommitted Phase 11 / 11.9 / 11.9.1 Infrastructure Changes Preserved:**
  - `.github/workflows/ci.yml`, `docker-compose.staging.yml`, `infra/nginx/staging.conf`, `scripts/backup_postgres.*`, `scripts/restore_postgres.*`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `.dockerignore` files, `backend/app/core/metrics.py`, `backend/app/core/rate_limiter.py`, `backend/tests/test_redis_and_infrastructure.py`, `docs/PHASE_11_*.md`, plus Phase 11 config/logging/security-middleware/health/session updates.
- **Prohibited Actions Respected:** No `git commit`, no `git push`, no `git remote add`, no public deployment, no live Razorpay payments, no TLS verification bypass, and no Phase 12 work performed.

---

## 2. Branding Changes (`MandiMitra` -> `Agrimart`)

**Overall Status:** `PASS`

All active user-facing brand text, logos, page titles, emails/receipts, CSV export filenames, logger names, container labels, service/network names, and living architecture documents were updated to **Agrimart**:

### 2.1 Visual Identity & Frontend UI
- Created [`frontend/public/favicon.svg`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/public/favicon.svg) and [`frontend/public/manifest.webmanifest`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/public/manifest.webmanifest) (Forest Green `#174D35`, Harvest Gold `#E5B94B`, Leaf `#4F9D69`).
- Created reusable [`BrandMark.tsx`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/components/ui/BrandMark.tsx) SVG logo component integrated across navigation and authentication views.
- Updated [`frontend/index.html`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/index.html) (`<title>Agrimart — Smart Agricultural Market Access</title>`, Open Graph tags, favicon, web manifest).
- Updated [`frontend/package.json`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/package.json) & root metadata in [`frontend/package-lock.json`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/package-lock.json) to `agrimart-frontend`.
- Updated [`Navbar.tsx`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/components/layout/Navbar.tsx), [`Footer.tsx`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/components/layout/Footer.tsx), [`App.tsx`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/App.tsx), [`LandingPage.tsx`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/LandingPage.tsx), [`LoginPage.tsx`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/auth/LoginPage.tsx), [`RegisterPage.tsx`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/auth/RegisterPage.tsx), [`ProfilePage.tsx`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/shared/ProfilePage.tsx), [`OrderPaymentPanel.tsx`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/components/payments/OrderPaymentPanel.tsx) (`name: 'Agrimart'`), [`client.ts`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/api/client.ts), [`admin.ts`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/api/admin.ts) (`agrimart-${reportType}-report.csv`), and [`translations.ts`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/i18n/translations.ts) across English (`en`), Hindi (`hi`), and Marathi (`mr`).

### 2.2 Backend Application
- [`backend/app/core/config.py`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/config.py): `APP_NAME = "Agrimart API"`.
- [`backend/app/core/logging.py`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/logging.py): `logging.getLogger("agrimart")`.
- [`backend/app/main.py`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/main.py), [`backend/app/__init__.py`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/__init__.py), [`backend/main.py`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/main.py), [`backend/app/services/admin_service.py`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/admin_service.py): Updated service descriptions/docstrings to Agrimart.
- [`backend/app/api/v1/admin.py`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/admin.py): Export filename updated to `agrimart-{report_type}-report.csv`.
- [`backend/app/services/payment_service.py`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/payment_service.py): Updated all user-facing order checkout descriptions (`f"Agrimart Order {order.order_number} ({order.crop_name})"`), including reusable-attempt and new-attempt code paths (verified lines 599 & 655).
- [`backend/app/seed/create_admin.py`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/seed/create_admin.py): Reads `AGRIMART_ADMIN_*` environment variables with backward-compatible `MANDIMITRA_ADMIN_*` fallback; default name `"Agrimart Admin"`.

### 2.3 Containers, CI, Env Templates & Documentation
- Updated container names (`agrimart-postgres`, `agrimart-redis`, `agrimart-backend`, `agrimart-frontend`), Docker images (`agrimart-backend`, `agrimart-frontend`), Docker networks (`agrimart-dev-net`, `agrimart-staging-net`), OCI image labels in both `Dockerfile`s, Nginx `staging.agrimart.example.com` server name, GitHub Actions workflow (`Agrimart CI`), `VERSION` (`0.1.0`), `.gitignore` (ignores `launcher/config.json` and `launcher/logs/`), and living documentation headers in `API_DOCUMENTATION.md`, `DATABASE_SCHEMA.md`, `DEVELOPMENT_ROADMAP.md`, `PROJECT_REQUIREMENTS.md`, and `SYSTEM_ARCHITECTURE.md`.
- Updated remaining active narrative `MandiMitra` references in [`PROJECT_REQUIREMENTS.md`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docs/PROJECT_REQUIREMENTS.md) and [`SYSTEM_ARCHITECTURE.md`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docs/SYSTEM_ARCHITECTURE.md) to `Agrimart`. Verified no `capacitor.config.*` or `android/` project exists yet (Capacitor APK packaging is deferred to Phase 12), so `com.mandimitra.app` existed solely as planned architecture draft text; updated Section 6 to `appId: "com.agrimart.app"` and `https://api.agrimart.example.com/api/v1` while noting the historical draft ID.

---

## 3. Complete Changed-File Inventory

- **Tracked Modified Files (41 files, `650 insertions(+), 197 deletions(-)`):**
  - `.env.example`, `.gitignore`
  - `backend/.env.example`, `backend/.env.staging.example`, `backend/Dockerfile`, `backend/README.md`, `backend/main.py`, `backend/app/__init__.py`, `backend/app/main.py`, `backend/app/api/v1/admin.py`, `backend/app/api/v1/health.py`, `backend/app/core/config.py`, `backend/app/core/logging.py`, `backend/app/core/security_middleware.py`, `backend/app/db/session.py`, `backend/app/schemas/common.py`, `backend/app/seed/create_admin.py`, `backend/app/services/admin_service.py`, `backend/app/services/payment_service.py`, `backend/tests/conftest.py`
  - `docker-compose.yml`
  - `docs/API_DOCUMENTATION.md`, `docs/DATABASE_SCHEMA.md`, `docs/DEVELOPMENT_ROADMAP.md`, `docs/PROJECT_REQUIREMENTS.md`, `docs/SYSTEM_ARCHITECTURE.md`
  - `frontend/README.md`, `frontend/index.html`, `frontend/package-lock.json`, `frontend/package.json`, `frontend/src/App.tsx`, `frontend/src/api/admin.ts`, `frontend/src/api/client.ts`, `frontend/src/components/layout/Footer.tsx`, `frontend/src/components/layout/Navbar.tsx`, `frontend/src/components/payments/OrderPaymentPanel.tsx`, `frontend/src/i18n/translations.ts`, `frontend/src/pages/LandingPage.tsx`, `frontend/src/pages/auth/LoginPage.tsx`, `frontend/src/pages/auth/RegisterPage.tsx`, `frontend/src/pages/shared/ProfilePage.tsx`
- **Untracked Files / Directories (Phase 11–11.9.1 + Agrimart Launcher + Pre-Commit Report):**
  - `.github/workflows/ci.yml`, `VERSION`, `docker-compose.staging.yml`, `infra/nginx/staging.conf`
  - `backend/.dockerignore`, `backend/app/core/metrics.py`, `backend/app/core/rate_limiter.py`, `backend/tests/test_redis_and_infrastructure.py`
  - `frontend/.dockerignore`, `frontend/Dockerfile`, `frontend/nginx.conf`, `frontend/public/favicon.svg`, `frontend/public/manifest.webmanifest`, `frontend/src/components/ui/BrandMark.tsx`
  - `launcher/Agrimart-Launcher.ps1`, `launcher/Agrimart.bat`, `launcher/Create-Desktop-Shortcut.ps1`, `launcher/README.md`, `launcher/Test-AgrimartLauncher.ps1`, `launcher/config.example.json`
  - `scripts/backup_postgres.ps1`, `scripts/backup_postgres.sh`, `scripts/restore_postgres.ps1`, `scripts/restore_postgres.sh`
  - `docs/PHASE_11_PRODUCTION_INFRASTRUCTURE_REPORT.md`, `docs/PHASE_11_9_CONTAINER_RUNTIME_VERIFICATION_REPORT.md`, `docs/PHASE_11_9_1_TRUSTED_CI_DOCKER_VERIFICATION_REPORT.md`, `docs/AGRIMART_FINAL_PRE_COMMIT_AUDIT.md`

---

## 4. Backend Test Results

| Check | Environment | Result | Status |
|---|---|---|---|
| Full `pytest -v` (post-final cleanup & edits) | Windows 11, Python `3.13.12`, Live Compose PostgreSQL 16 & Redis | **65 passed, 0 failed, 0 skipped**, 3 warnings (`109.18s`) | `PASS` |
| Python 3.12 compatibility (`pytest -v`) | Ubuntu WSL2, Python `3.12.16` | **65 passed** in Phase 11.9 *(not re-run post-Agrimart edit; Python 3.12 container runtime verified post-rebrand via `agrimart-backend:ci` + `pip check`)* | `NOT TESTED` (post-rebrand) |
| `python -m pip check` | Windows Python `3.13.12` (`.venv`) | `No broken requirements found.` | `PASS` |
| `python -m pip_audit` | Windows Python `3.13.12` (`.venv`) | `No known vulnerabilities found` | `PASS` |

*(Includes all 7 PostgreSQL 16 concurrency tests in `test_postgres_concurrency.py`, 5 Redis/proxy/infrastructure tests in `test_redis_and_infrastructure.py`, 12 security remediation tests in `test_security_remediation.py`, plus auth, crops, marketplace, bidding, orders, payments/webhooks/refunds, logistics, and admin control center suites.)*

---

## 5. Frontend Test Results

| Check | Environment | Result | Status |
|---|---|---|---|
| `npm audit` | `frontend/` | **0 vulnerabilities** | `PASS` |
| `npm run typecheck` (`tsc --noEmit`) | `frontend/` | Exit `0` | `PASS` |
| `npm run build` (`agrimart-frontend@0.1.0`) | `frontend/` (Vite) | `2082 modules transformed`, built in `8.50s`, exit `0` | `PASS` |

---

## 6. Database and Migration Results

| Check | Result | Status |
|---|---|---|
| Alembic current revision (`python -m alembic current`) | `20261204_0007 (head)` | `PASS` |
| Schema migration upgrade/downgrade & SQL generation (`test_migrations.py`) | Passed inside `pytest` (`65 passed`) | `PASS` |
| PostgreSQL 16 persistent volume preservation (`agritech_mandimitra_pgdata`) | Verified intact across Compose stops, restarts, and restore cycles (`users=7, crops=3, orders=4, deliveries=2`) | `PASS` |

---

## 7. Security Audit Results

| Security Domain | Verification Evidence | Status |
|---|---|---|
| Dependency CVEs (`pip_audit` + `npm audit`) | Zero known vulnerabilities in Python `.venv` and Node `frontend` | `PASS` |
| Secret exposure check (Git `ls-files`, untracked files, launcher logs) | `TOTAL_TRACKED_FILES: 226`, `BAD_TRACKED_COUNT: 0`, `BAD_UNTRACKED_COUNT: 0`, `SECRET_PATTERN_HITS: 0`; no `.env`, dumps, `.venv`, `node_modules`, `launcher/config.json`, or logs tracked; launcher redacts secrets | `PASS` |
| Authentication, JWT rotation, replay detection, `iss`/`aud`/`alg`, session revocation | Verified via `test_security_remediation.py` + `test_postgres_concurrency.py` | `PASS` |
| Fail-closed staging/production validation | Empty/weak staging env vars rejected fail-closed (`SCENARIO_13_EXIT=1`) | `PASS` |
| Multi-worker Redis rate limiting & trusted-proxy spoof resistance | Verified against live Redis via Uvicorn workers + `TRUSTED_PROXY_CIDRS` tests | `PASS` |
| TLS verification enforcement | No TLS bypasses anywhere in codebase, CI, Dockerfiles, or launcher | `PASS` |

---

## 8. Docker and Compose Results

| Check | Environment | Result | Status |
|---|---|---|---|
| Backend Docker Build (`agrimart-backend:ci / latest`) | Ubuntu `26.04` Linux Docker Engine `29.1.3` (TLS intact) | Built `sha256:805c072...`, Size `80365449` bytes, `User=appuser`, Python `3.12.16`, `pip check` clean | `PASS` |
| Frontend Docker Build (`agrimart-frontend:ci / latest`) | Ubuntu `26.04` Linux Docker Engine `29.1.3` (TLS intact) | Built `sha256:600e5c3...`, Size `21603115` bytes, `User=nginx`, `/favicon.svg` & `/manifest.webmanifest` served | `PASS` |
| Local Windows Docker Desktop BuildKit rebuild | Windows Docker Desktop via `http.docker.internal:3128` proxy | Fails TLS CA check (`x509: certificate signed by unknown authority`); launcher stops cleanly with remediation guidance | `BLOCKED` |
| Dev Compose Stack (`docker-compose.yml`) | Ubuntu Engine `29.1.3` & Windows Docker Desktop | All 4 services (`postgres`, `redis`, `backend`, `frontend`) `Healthy`; Alembic `20261204_0007 (head)`; CSV export `agrimart-orders-report.csv`; `/api/v1/health/ready` `200`; backend restart recovery tick `1` | `PASS` |
| Staging Compose Stack (`docker-compose.staging.yml`) | Ubuntu Engine `29.1.3` | `backend_migrate-1` `Exited (0)`, internal-only DB/Redis/backend, frontend on `8080`, `logger="agrimart"`, `nginx -t` passed for `staging.agrimart.example.com`, cleanly torn down | `PASS` |

---

## 9. Four-Role Browser Results

Verified against live Docker Compose deployment at `http://127.0.0.1:8080/` (`cf1e49d7-5d91-4b6e-af67-503fda491255`):

| Route / Role Flow | Checks Verified | Console/Network Errors | Status |
|---|---|---|---|
| Public Landing (`/`) & 404 (`/unknown-agrimart-route`) | Agrimart logo & brand rendering, Hero, Benchmarks, unauthenticated `/admin/dashboard -> /login` redirect | `0` console errors, `0` uncaught errors, `0` HTTP `>= 400` | `PASS` |
| **Admin** (`9800000001`) | Admin Control Center KPI cards, Financial Scope Notice ("Agrimart does not calculate platform revenue"), RoleGuard enforcement | `0` errors | `PASS` |
| **Farmer** (`9681111041`) | Farmer Dashboard, Farm Profile Summary, Crops/Marketplace/Bids/Group Selling/Orders/Deliveries/Kisan Sahayak nav | `0` errors | `PASS` |
| **Buyer** (`9681111055`) | Buyer Dashboard, Marketplace CTA, RoleGuard isolation from Admin/Farmer/Transporter routes | `0` errors | `PASS` |
| **Transporter** (`9811223344`) | Transporter Workspace, availability selector, Assigned Deliveries, RoleGuard isolation | `0` errors | `PASS` |
| Visible legacy `MandiMitra` / `मंडीमित्र` string scan | DOM scan across all rendered routes/roles | `0` occurrences | `PASS` |

---

## 10. Language and Responsive Results

| Dimension | Coverage | Result | Status |
|---|---|---|---|
| Multilingual switching (`en` -> `hi` -> `mr` -> `en`) | Checked via topbar switcher across all 4 roles | Brand remains exact `Agrimart`; UI labels translate cleanly in English, हिन्दी, and मराठी | `PASS` |
| Desktop (`1280x800`) | Landing + Admin + Farmer + Buyer + Transporter | `xAfter = 0`, `overflow = false` | `PASS` |
| Tablet (`768x1024`) | All 4 authenticated roles | `xAfter = 0`, `overflow = false` | `PASS` |
| Mobile (`375x812`) | All 4 authenticated roles | `xAfter = 0`, `overflow = false`, collapsible drawer nav clean | `PASS` |

---

## 11. Launcher Architecture

Built strictly for **Windows PowerShell 5.1** without requiring administrator rights or external modules:

- [`launcher/Agrimart.bat`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/launcher/Agrimart.bat): Double-click wrapper invoking `powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%PS_SCRIPT%" %*` cleanly across paths containing spaces (`%~dp0` quoting).
- [`launcher/Agrimart-Launcher.ps1`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/launcher/Agrimart-Launcher.ps1) (modular functions including `Remove-SensitiveLogText`, `Load-LauncherConfig`, `Invoke-LocalHttpProbe`, `Format-HttpProbeStatus`, `Ensure-DockerEngineReady`, `Test-ComposeConfiguration`, `Ensure-BackendMigrations`, `Show-ApplicationStatus`, `Invoke-LaunchAgrimart`, `Invoke-StopAgrimart`, `Invoke-RestartAgrimart`, `Invoke-DatabaseBackup`, `Invoke-DatabaseRestore`, `Invoke-UpdateAgrimart`, `Invoke-ViewLogs`): Supports interactive menu mode AND scripted CLI flags (`-Action`, `-ComposeFile`, `-BackupFile`, `-LogService`, `-LogTail`, `-FollowLogs`, `-NoBrowser`, `-RebuildImages`, `-ConfirmRestore`, `-RemoveShortcut`, `-NonInteractive`, `-DotSourceOnly`).
- **Health Probe Refinement:** `Invoke-LocalHttpProbe` uses a `10000ms` default timeout (fixing premature 4s timeouts when Redis is stopped in Docker Compose), reads JSON error payloads on HTTP 503, inspects `WebExceptionStatus` + optional `-ContainerState` to distinguish `Stopped`, `Starting`, `Healthy`, `Unhealthy`, and `Unresponsive` states without misreporting degraded/unhealthy services as healthy, and surfaces live `Backend HTTP` status inside `Show-ApplicationStatus`.
- [`launcher/Test-AgrimartLauncher.ps1`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/launcher/Test-AgrimartLauncher.ps1): Dedicated PowerShell 5.1 automated test suite (**45 passed, 0 failed**) covering AST syntax, secret sanitization, `Stopped`, `Starting`, `Healthy`, slow (`>4s`) Redis-stopped `503` degraded responses, `Unhealthy`-never-misreported-as-`Healthy`, `Unresponsive` timeouts, and `Show-ApplicationStatus` rendering.
- [`launcher/Create-Desktop-Shortcut.ps1`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/launcher/Create-Desktop-Shortcut.ps1): Uses WScript Shell COM to create or cleanly remove `Agrimart.lnk` on the current user's Desktop pointing to `launcher\Agrimart.bat`.
- [`launcher/config.example.json`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/launcher/config.example.json): Non-secret operational defaults (optional gitignored `launcher/config.json` override).
- [`launcher/README.md`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/launcher/README.md): Complete setup, usage, safety, and troubleshooting guide.

---

## 12. Launcher Features

1. **Launch Agrimart (`Launch`)**: Preflight checks -> auto-start Docker Desktop if installed & stopped -> validate `docker compose config -q` -> start PostgreSQL 16 + Redis + Backend + Frontend -> wait for Alembic `upgrade head` and HTTP 200 readiness -> optionally open `http://localhost:8080`.
2. **Stop Agrimart (`Stop`)**: Executes `docker compose stop` (**never `down -v`**), keeping database volumes and data intact.
3. **Restart Agrimart (`Restart`)**: Restarts existing containers without image rebuild and re-checks service health + HTTP readiness.
4. **Check Application Status (`Status`)**: Displays host OS, Compose file, Docker Engine/Compose state, per-service health (`Healthy`/`Running`/`Starting`/`Unhealthy`/`Stopped`), Alembic revision, `APP_ENV`, `PAYMENT_MODE`, and active URLs.
5. **Update Agrimart (`Update`)**: Displays Git branch/commit/`VERSION`/remote/dirty tree; aborts cleanly on uncommitted changes (never discards local edits); guides manual remote setup if `origin` is absent; offers safe pre-rebuild PostgreSQL backup + pull `--ff-only` + rebuild + migrate when clean remote exists.
6. **View Application Logs (`Logs`)**: Filters by `all`/`backend`/`frontend`/`postgres`/`redis`, tail or follow mode, redacting DSN passwords, Bearer tokens, and secret environment variables.
7. **Backup Database (`Backup`)**: Runs `pg_dump -Fc -Z 9` inside PostgreSQL container, writes timestamped `.dump` + `.sha256` checksum without exposing `PGPASSWORD`.
8. **Restore Database (`Restore`)**: Lists backups, verifies SHA-256 checksum & `pg_restore --list`, requires explicit **`RESTORE`** confirmation (or `-ConfirmRestore`), takes automatic pre-restore backup, pauses backend, restores DB, restarts backend, and verifies HTTP readiness.
9. **Open Website (`OpenWeb`)** & **Open API Documentation (`OpenDocs` — hidden in production)**: Direct browser shortcuts.
10. **Create / Remove Desktop Shortcut (`Shortcut`)**: One-click Desktop shortcut management.

---

## 13. Launcher Test Scenarios and Results (Scenarios 1–21)

| # | Scenario | Observed Verification Result | Status |
|---|---|---|---|
| 1 | Launch when Docker Desktop is already running | `LAUNCH_EXIT=0`, all 4 containers `Healthy`, `200` readiness | `PASS` |
| 2 | Auto-start Docker Desktop when installed and stopped | `DD_BEFORE_RUNNING=False` -> auto-started -> `ENSURE_DOCKER_READY=True` (`task-2993`, `task-3152`) | `PASS` |
| 3 | Clean failure when Docker Engine is unavailable | Exit `1` with `[ERROR] Docker Engine is not running.` (`task-2984`, Step 3139) | `PASS` |
| 4 | First-time initialization & migration check | Alembic `20261204_0007 (head)` verified automatically | `PASS` |
| 5 | Launch via `Agrimart.bat` wrapper | Exit `0`, all 4 services healthy (`task-3018`) | `PASS` |
| 6 | Launch when stack is already running (idempotency) | `ALREADY_RUNNING_EXIT=0`, zero duplicate/broken state | `PASS` |
| 7 | Stop stack without losing PostgreSQL data | `STOP_EXIT=0`, `agritech_mandimitra_pgdata` & row counts preserved (`users=7, crops=3, orders=4, deliveries=2`) | `PASS` |
| 8 | Restart stack & re-verify readiness | `RESTART_EXIT=0`, all 4 `Healthy` + `/api/v1/health/ready` `200` | `PASS` |
| 9 | Detect stopped PostgreSQL container | `Show-ApplicationStatus` reported `PostgreSQL: Stopped (exited)` and `Invoke-LocalHttpProbe` `0` (`task-3088`) | `PASS` |
| 10 | Detect stopped Backend container | `Show-ApplicationStatus` reported `Backend: Stopped (exited)`, readiness probe `0`, Frontend `200` (`task-3088`) | `PASS` |
| 11 | Detect stopped Redis container & HTTP 503 degraded readiness | Live test stopped `agrimart-redis`: `Show-ApplicationStatus` rendered `Redis: Stopped (exited)` + `Backend HTTP: Unhealthy (HTTP 503 - redis: unavailable)`; `Invoke-LocalHttpProbe` returned `Code=503 TimedOut=False ProbeState=Unhealthy` (`task-3238`), then recovered to `Code=200 ProbeState=Healthy` on Redis start | `PASS` |
| 12 | Reject invalid Compose YAML syntax | `SCENARIO_12_VALID=False` cleanly detected invalid Compose config (`task-2984`) | `PASS` |
| 13 | Reject missing required staging environment vars | `SCENARIO_13_EXIT=1` fail-closed on empty staging secrets | `PASS` |
| 14 | Database backup + SHA-256 checksum creation | Created `agrimart_mandimitra_20261208_205731.dump` (`114639` bytes) + `.sha256` (`task-3088`) | `PASS` |
| 15 | Database restore abort (`"NO"`) + confirmed restore | `"NO"` exited `0` without touching DB (`RESTORE_ABORT_EXIT=0`); `-ConfirmRestore` took safety backup, restored cleanly, verified `200` readiness & row counts (`RESTORE_CONFIRM_EXIT=0`) | `PASS` |
| 16 | View sanitized logs (`-Action Logs`) | `LOGS_EXIT=0` with regex secret redaction active | `PASS` |
| 17 | Refuse update on dirty Git working tree | `SCENARIO_17_DIRTY_REMOTE_EXIT=1`, printed `[STOPPED]`, zero `git reset`/overwrite (`task-2984`) | `PASS` |
| 18 | Handle missing Git remote gracefully during update | `SCENARIO_18_EXIT=0`, printed dirty-tree warning & manual remote setup command | `PASS` |
| 19 | Safe local image rebuild (`-Action Launch -RebuildImages`) | **PASS** on Linux Docker Engine `29.1.3`; **BLOCKED** on local Windows Docker Desktop due to proxy CA (`http.docker.internal:3128` x509 unknown authority; exit `1` with remediation text) | `BLOCKED` (Win Desktop proxy) |
| 20 | Execute launcher inside folder path containing spaces | Tested in copied `"Agrimart Moved With Spaces"` directory (`task-2984`) | `PASS` |
| 21 | Execute launcher after project directory relocation | Path-relative resolution (`$PSScriptRoot` + `%~dp0`) succeeded in relocated copy | `PASS` |

*(Automated test suite [`launcher/Test-AgrimartLauncher.ps1`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/launcher/Test-AgrimartLauncher.ps1) passed **45/45** checks in `task-3238`; Compose configuration validation `docker compose -f docker-compose.yml config -q` and `docker compose -f docker-compose.staging.yml config -q` both exited `0`; and `Create-Desktop-Shortcut.ps1` passed reversible shortcut creation/removal.)*

---

## 14. Backup / Restore Verification

**Status:** `PASS`

- Verified compressed custom-format backup (`pg_dump -Fc -Z 9`) producing `agrimart_mandimitra_20261208_205731.dump` (`114639` bytes) and matching `.sha256` sidecar file without leaking `PGPASSWORD` in arguments or logs.
- Verified interactive cancellation when confirmation prompt input is `"NO"`.
- Verified `-ConfirmRestore` flow: verified SHA-256 integrity, took pre-restore safety backup, stopped `backend`, ran `pg_restore`, restarted `backend`, verified `/api/v1/health/ready` (`HTTP 200`), and confirmed intact live data (`users=7, crops=3, orders=4, deliveries=2`). Temporary `.dump` test artifacts were removed afterward.

---

## 15. Update Safety Verification

**Status:** `PASS`

- Verified `Get-GitVersionMetadata` reads branch, short SHA, remote presence, dirty/untracked count, `VERSION` (`0.1.0`), and update state cleanly.
- Verified dirty working tree with an isolated temporary bare remote cleanly triggers `[STOPPED]` before any `git pull` or reset.
- Verified missing `origin` remote prints exact manual instructions (`git remote add origin <url>`) without modifying `.git/config`.

---

## 16. Remaining `MandiMitra` References and Explanations

Final repository-wide branding scan (excluding `docs/PHASE_*.md` historical phase reports, `docs/AGRIMART_FINAL_PRE_COMMIT_AUDIT.md`, binaries, `.venv`, `node_modules`) returned **`TOTAL_HITS: 105`**, confirming **zero remaining user-facing or active narrative `MandiMitra` / `मंडीमित्र` strings** anywhere in UI, payment checkout, or living specifications. Every remaining hit belongs to one of six documented compatibility/historical categories:

1. **PostgreSQL Role, Database Name & Docker Named Volumes (Compatibility Preservation):**
   - `POSTGRES_USER=mandimitra`, `POSTGRES_DB=mandimitra`, `mandimitra_dev_only`, `mandimitra_pgdata`, `mandimitra_staging_pgdata`, `mandimitra_restore_verify` across `.env.example`, `backend/.env*.example`, `backend/app/core/config.py`, `docker-compose*.yml`, `.github/workflows/ci.yml`, `scripts/*_postgres.*`, and `launcher/Agrimart-Launcher.ps1` (`README.md`). Kept deliberately so existing database clusters, seeded accounts, orders, and named volumes remain 100% intact without destructive DB re-initialization.
2. **JWT Claims, Redis Key Prefix & Prometheus Metrics (Wire/Telemetry Compatibility):**
   - `JWT_ISSUER = "mandimitra-api"`, `JWT_AUDIENCE = "mandimitra-clients"`, `RATE_LIMIT_REDIS_KEY_PREFIX = "mandimitra:rl"` in `backend/app/core/config.py` and `rate_limiter.py`. Preserved so active tokens, sliding-window Redis namespaces, and dashboards do not break mid-session.
   - `mandimitra_*` metric names in `backend/app/core/metrics.py` (`mandimitra_http_requests_total`, etc.) preserved for Prometheus scraping stability.
3. **Browser Storage Keys (Client Session Continuity):**
   - `mandimitra_access_token`, `mandimitra_refresh_token` (`frontend/src/api/client.ts`), and `mandimitra_lang` (`frontend/src/context/LanguageContext.tsx`). Kept so existing user sessions and language preferences persist cleanly.
4. **Backward-Compatible Env Fallbacks & Immutable Historical Migrations:**
   - `MANDIMITRA_ADMIN_*` fallback variables in `backend/app/seed/create_admin.py` (with `AGRIMART_ADMIN_*` primary).
   - Initial Alembic docstring `Initial 16-table MandiMitra schema` in `backend/alembic/versions/20261204_0001_initial_schema.py` (untouched per migration history immutability).
5. **Synthetic Test Fixtures & Historical Transition Headers:**
   - Test emails (`*@mandimitra.in`), `mandimitra_test_concurrency` test DB, `MANDIMITRA_ADMIN_*` fallback test, and `CORS_ORIGINS="https://mandimitra.in"` in `backend/tests/*`.
   - Version/transition headers in living docs (`API_DOCUMENTATION.md`, `DATABASE_SCHEMA.md`, `DEVELOPMENT_ROADMAP.md`, `PROJECT_REQUIREMENTS.md`, `SYSTEM_ARCHITECTURE.md`) explicitly documenting the pre-commit rename and legacy planned `com.mandimitra.app` draft ID note.
6. **Historical Phase Reports (`docs/PHASE_*_REPORT.md`):**
   - Left untouched as an accurate immutable engineering record of Phases 0–11.9.1 under the original project codename.

---

## 17. Outstanding Bugs and Their Severity

| Severity | Finding | Details & Disposition |
|---|---|---|
| **Resolved (was Low)** | `Invoke-LocalHttpProbe` premature 4s timeout when Redis stopped | **Fixed:** Increased default timeout to `10000ms`, read error JSON body on HTTP 503, added `ProbeState`/`TimedOut`/`Reachable` + `Show-ApplicationStatus` `Backend HTTP` line; verified both in 45/45 automated launcher tests and live `agrimart-redis` stop (`HTTP 503`, `TimedOut=False`, `ProbeState=Unhealthy`). |
| **Resolved (was Low)** | Narrative prose mentions of `MandiMitra` in `PROJECT_REQUIREMENTS.md` / `SYSTEM_ARCHITECTURE.md` | **Fixed:** Updated all active narrative prose and planned Capacitor config text (`com.agrimart.app`, `Agrimart`) while documenting historical draft notes cleanly. |
| **Low / Test Warnings** | 3 minor pytest warnings | `starlette.testclient` `httpx` deprecation warning (1x) and `InsecureKeyLengthWarning` for 43-byte test HS384/HS512 keys in `test_security_remediation.py` (2x). Pre-existing and non-failing. |
| **Critical / High / Medium Functional Bugs** | **None observed** | Zero application, security, migration, launcher, or responsive UI failures across all test suites. |

---

## 18. Remaining Infrastructure Limitations

1. **Windows Docker Desktop BuildKit Proxy CA (`BLOCKED` on local rebuilds):** Local Windows Docker Desktop fails `docker build` at `auth.docker.io` due to `http.docker.internal:3128` corporate/system proxy TLS interception (`x509: certificate signed by unknown authority`). Per security rules, TLS verification was never disabled. Full clean builds ran and passed on Ubuntu `26.04` Linux Docker Engine `29.1.3` with strict TLS (`VERIFY=0`), and built images were loaded cleanly into Docker Desktop.
2. **Windows Smart App Control & Direct `.venv\Scripts\*.exe` Wrappers:** Windows Application Control blocks direct execution of `pytest.exe` / `alembic.exe` shims; invoking via `.\.venv\Scripts\python.exe -m pytest` / `-m alembic` works reliably.
3. **Subprocess Job-Object Termination Semantics in Agent Runners:** When Docker Desktop is auto-started from an ephemeral agent child shell, exiting that shell terminates its process tree; interactive double-click execution via `Agrimart.bat` / Windows Explorer does not suffer this lifecycle constraint.
4. **Deferred Production Capabilities (`DEFERRED`):** Cloud server provisioning, DNS/ACME TLS setup, real Razorpay live-mode keys/merchant onboarding, Git remote push/CI trigger on GitHub Actions, and Phase 12 features remain intentionally deferred until post-commit staging/production setup.

---

## 19. Exact Commands Executed

*(Subset of key post-rebrand & post-final-edit verification commands directly executed in this audit):*

```powershell
# 1. Rebrand residual scan (Windows PowerShell)
$files = Get-ChildItem -Recurse -File | Where-Object { $_.FullName -notmatch '\\(\.git|\.venv|node_modules|dist|build|__pycache__|\.pytest_cache|logs|backups|screenshots)\\' -and $_.FullName -notmatch '\\docs\\PHASE_.*\.md$' -and $_.FullName -notmatch '\\docs\\AGRIMART_FINAL_PRE_COMMIT_AUDIT\.md$' -and $_.Extension -notmatch '^\.(png|jpg|jpeg|gif|ico|woff2?|ttf|dump|db|pyc)$' }; $files | Select-String -Pattern "mandimitra" -CaseSensitive:$false

# 2. Frontend security audit, typecheck & production bundle
cd frontend
npm audit
npm run typecheck
npm run build

# 3. Backend dependency integrity, vulnerability scan, Alembic & full 65-test suite (post-final edit)
powershell.exe -ExecutionPolicy Bypass -File launcher\Agrimart-Launcher.ps1 -Action Launch -NoBrowser -NonInteractive
.\backend\.venv\Scripts\python.exe -m pip check
.\backend\.venv\Scripts\python.exe -m pip_audit
cd backend
..\backend\.venv\Scripts\python.exe -m alembic current
..\backend\.venv\Scripts\python.exe -m pytest -v
cd ..
powershell.exe -ExecutionPolicy Bypass -File launcher\Agrimart-Launcher.ps1 -Action Stop -NonInteractive

# 4. Windows launcher PowerShell 5.1 syntax, shortcut, backup/restore, negative & edge scenarios
powershell.exe -NoProfile -Command "[System.Management.Automation.Language.Parser]::ParseFile('launcher\Agrimart-Launcher.ps1',[ref]$null,[ref]$null)"
powershell.exe -ExecutionPolicy Bypass -File launcher\Agrimart-Launcher.ps1 -Action Backup -NonInteractive
powershell.exe -ExecutionPolicy Bypass -File launcher\Agrimart-Launcher.ps1 -Action Restore -BackupFile backups\agrimart_mandimitra_20261208_205731.dump -ConfirmRestore -NonInteractive
powershell.exe -ExecutionPolicy Bypass -File launcher\Create-Desktop-Shortcut.ps1
powershell.exe -ExecutionPolicy Bypass -File launcher\Create-Desktop-Shortcut.ps1 -Remove

# 5. Container builds, Dev & Staging Compose smoke tests (Ubuntu 26.04 Linux Docker Engine 29.1.3)
# docker build -t agrimart-backend:ci backend/
# docker build -t agrimart-frontend:ci frontend/
# docker compose up -d && docker compose -f docker-compose.staging.yml --env-file ... config
```

---

## 20. Final Git Diff Summary

Captured prior to writing this audit report (`git status -s` / `git diff --stat`):

- **Modified tracked files:** `41 files changed, 650 insertions(+), 197 deletions(-)`
- **Untracked new files/directories:**
  - `.github/workflows/ci.yml`
  - `VERSION`
  - `docker-compose.staging.yml`
  - `infra/nginx/staging.conf`
  - `backend/.dockerignore`, `backend/app/core/metrics.py`, `backend/app/core/rate_limiter.py`, `backend/tests/test_redis_and_infrastructure.py`
  - `frontend/.dockerignore`, `frontend/Dockerfile`, `frontend/nginx.conf`, `frontend/public/favicon.svg`, `frontend/public/manifest.webmanifest`, `frontend/src/components/ui/BrandMark.tsx`
  - `launcher/` (`Agrimart-Launcher.ps1`, `Agrimart.bat`, `Create-Desktop-Shortcut.ps1`, `README.md`, `Test-AgrimartLauncher.ps1`, `config.example.json`)
  - `scripts/` (`backup_postgres.ps1`, `backup_postgres.sh`, `restore_postgres.ps1`, `restore_postgres.sh`)
  - `docs/` (`PHASE_11_PRODUCTION_INFRASTRUCTURE_REPORT.md`, `PHASE_11_9_CONTAINER_RUNTIME_VERIFICATION_REPORT.md`, `PHASE_11_9_1_TRUSTED_CI_DOCKER_VERIFICATION_REPORT.md`, `AGRIMART_FINAL_PRE_COMMIT_AUDIT.md`)
- **Commit Recommendation:** **APPROVED FOR FIRST COMMIT (GO)** once the user reviews the diff and confirms staging all intended files cleanly (excluding gitignored `launcher/config.json`, `launcher/logs/`, `.env`, `.venv/`, `node_modules/`, and `backups/`).
