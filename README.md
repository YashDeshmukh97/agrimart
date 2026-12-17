# Agrimart

**Agrimart** is a full-stack, multilingual (**English**, **हिन्दी**, **मराठी**) agricultural marketplace and market-access platform connecting **Farmers**, **Buyers**, **Transporters**, and **Administrators** with transparent mandi intelligence, collective group selling, and escrow-style payment & delivery tracking.

---

## Live Demo

- **Web App:** https://agrimart.up.railway.app
- **Backend API (Health Check):** https://agrimart-api.up.railway.app/api/v1/health/ready

> **Note:** The live deployment runs in `PAYMENT_MODE=test` (demo checkout only — no real money is charged).

---

## 1. Problem Statement & Solution

Smallholder farmers often face fragmented price discovery, middleman opacity, and difficulty fulfilling large bulk buyer orders. **Agrimart** provides:
- Direct crop listing, buyer discovery, and structured bidding/negotiation.
- **Mandi Intelligence** with APMC modal/min/max price comparisons, CSV bulk import, and optional Data.gov.in sync.
- **Buyer Demand Discovery** so farmers see active regional procurement needs.
- **Group Selling & Collective Procurement** allowing multiple farmers to pool produce, convert bulk bids into collective orders, and compute deterministic `Decimal` pro-rata farmer allocations.
- **Kisan Sahayak** assistant with a deterministic PostgreSQL-grounded fallback across EN/HI/MR and optional Google Gemini integration.

---

## 2. Major Features & User Roles

| Role | Capabilities |
|---|---|
| **Farmer** | Dashboard ("Farm Pulse"), crop listing CRUD with local illustrative SVG previews, incoming bid negotiation, Buyer Demand discovery, Mandi Intelligence & price alerts, Group Selling pool creation/joining, order tracking, and Kisan Sahayak assistant. |
| **Buyer** | Marketplace search/filters/sorting, crop detail & bidding, bid-to-order conversion, Razorpay test-mode checkout, delivery address management, collective pool bidding, and order tracking. |
| **Transporter** | Assigned delivery queue, availability status (`available`/`busy`/`offline`), pickup/in-transit/delivery status transitions, and delivery metrics. |
| **Admin** | Control center, user verification/moderation, crop listing moderation, pool & order oversight, manual farmer payout settlement, mandi CSV/Data.gov sync, CSV report exports, and audit logs. |

---

## 3. Technology Stack

- **Backend:** Python 3.11+ (verified on 3.13), FastAPI, SQLAlchemy 2.0, Pydantic v2, Alembic, Argon2id (`pwdlib` / `argon2-cffi`), PyJWT, `psycopg` v3
- **Database & Cache:** PostgreSQL 16, Redis 7.4 (distributed sliding-window rate limiting)
- **Frontend:** React 18, TypeScript, Vite 6, Tailwind CSS, React Router 7, Lucide React, Recharts
- **Infrastructure & Tooling:** Docker, Docker Compose, Nginx, GitHub Actions CI, PowerShell 5.1 Windows Launcher

---

## 4. Architecture Overview

- **Frontend (`frontend/`):** React SPA served in Docker via Nginx (`:8080`, proxying `/api/v1/` to `backend:8000`) or locally via Vite (`:5173`).
- **Backend (`backend/`):** Modular FastAPI service (`/api/v1/*`) with row-level PostgreSQL locking (`SELECT ... FOR UPDATE`), security-hardening middleware, and Alembic migrations (`20261210_0009` head).
- **Data Stores:** PostgreSQL 16 for transactional domain data (`Numeric` precision for quantities and currency) and Redis 7.4 for rate limiting.

---

## 5. Environment Configuration

Copy the root template without committing real secrets:

```powershell
Copy-Item .env.example .env
```

Review `.env` before running:
- `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`: Local Compose defaults are provided in `docker-compose.yml` for development; staging/production require strong custom credentials.
- `JWT_SECRET_KEY`: Must be a strong 32+ character secret in `staging`/`production`.
- `GEMINI_API_KEY` & `GEMINI_MODEL`: Optional for Kisan Sahayak AI.
- `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`: Optional test-mode keys (`PAYMENT_MODE=test`, `PAYMENT_ALLOW_LIVE=false`).
- `DATA_GOV_API_KEY`: Optional for admin Data.gov.in mandi price sync.

---

## 6. Windows Quick Start (Launcher)

For Windows 10/11 with Docker Desktop:

```cmd
launcher\Agrimart.bat
```

Or run directly in PowerShell 5.1:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\launcher\Agrimart-Launcher.ps1
```

The launcher manages `.env` checks, Docker Compose startup, Alembic migrations, `/api/v1/health/ready` probing, backups, and clean shutdown without deleting database volumes.

---

## 7. Docker Compose Setup

Start the full 4-service stack (`postgres`, `redis`, `backend`, `frontend`):

```powershell
docker compose -f docker-compose.yml up -d
```

Run database migrations inside the backend container:

```powershell
docker compose -f docker-compose.yml exec -T backend python -m alembic upgrade head
```

Verify readiness:
- Frontend: `http://localhost:8080`
- Backend readiness: `http://localhost:8000/api/v1/health/ready`

*(To stop without deleting data volumes, run `docker compose -f docker-compose.yml stop` or `down` — never use `down -v` if you want to keep persistent database data.)*

---

## 8. Local Development Setup (Without Full Docker Build)

### A. Start PostgreSQL & Redis Only

```powershell
docker compose -f docker-compose.yml up -d postgres redis
```

### B. Backend (`backend/`)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```

Seed an admin account if needed:

```powershell
.venv\Scripts\python.exe -m app.seed.create_admin
```

### C. Frontend (`frontend/`)

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

Frontend runs at `http://localhost:5173` and defaults to `http://localhost:8000/api/v1`.

---

## 9. Test & Verification Commands

- **Backend SQLite unit/integration suite:**
  ```powershell
  cd backend
  $env:RATE_LIMIT_BACKEND = "memory"
  .venv\Scripts\python.exe -m pytest --ignore=tests/test_postgres_concurrency.py -v
  ```
- **Frontend typecheck & production build:**
  ```powershell
  cd frontend
  npm run typecheck
  npm run build
  ```
- **Windows Launcher suite:**
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File .\launcher\Test-AgrimartLauncher.ps1
  ```

---

## 10. Demo Limitations & External Dependencies

- **Kisan Sahayak AI:** Live Gemini generation is currently blocked by upstream Google API availability/timeouts (`503`/`504`) in our test environment. Supported single-topic queries (own crops, marketplace, buyer demand, mandi prices, group pools, account summary, crop listing guidance) are handled **deterministically from PostgreSQL** across EN/HI/MR (`Rule-Based Summary (Non-AI)`), while unsupported open-ended queries return an honest `503` when Gemini is unavailable.
- **Razorpay Payments:** Configured strictly for **test mode** (`PAYMENT_MODE=test`, `PAYMENT_ALLOW_LIVE=false`). No live payments or automated farmer bank payouts are active; collective pool settlements use an admin manual settlement workflow.
- **Data.gov.in Mandi Sync:** Requires a valid `DATA_GOV_API_KEY` and manual admin trigger (`POST /api/v1/admin/mandi-prices/sync-data-gov`). Automated background `PriceAlert` dispatching is not active yet.
- **SMS/OTP & Email:** Outbound SMS/OTP verification and SMTP email delivery are not implemented; user verification is moderated by admins.

---

## 11. Security & Payment-Mode Notes

- Passwords use **Argon2id**; JWT access/refresh tokens enforce strict `iss`/`aud`/`exp`/`type` claims and atomic refresh-token rotation.
- `RATE_LIMIT_BACKEND` uses Redis sliding-window throttling (including auth, password change, payments, admin CSV exports, and AI endpoints).
- Live Razorpay mode is blocked at startup unless `APP_ENV=production` and `PAYMENT_ALLOW_LIVE=true` are explicitly set with `rzp_live_*` keys.

---

## 12. Current Project Status & Future Work

- **Local MVP & Hackathon Demo:** Complete and verified locally (backend APIs, PostgreSQL schema `20261210_0009`, React EN/HI/MR UI, local illustrative crop SVG previews, deterministic Kisan Sahayak, and Windows Launcher).
- **Android APK:** Not implemented yet (planned Capacitor WebView packaging).
- **Cloud Production Deployment:** Not deployed; staging Compose and Nginx templates require managed TLS/HTTPS certificates, off-site backups, and production secrets before public launch.
