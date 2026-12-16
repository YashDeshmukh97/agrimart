# Agrimart Presentation Demo Environment

## Overview

This directory contains an **isolated demonstration setup** for Agrimart (`presentation/seed_demo.py`, `presentation/DEMO_SETUP.md`, and `presentation/screenshots/`). It uses a dedicated PostgreSQL database (`agrimart_presentation_demo`) so the persistent `mandimitra` database, Alembic migration history, and uncommitted project work remain completely untouched.

- **Database isolation:** `agrimart_presentation_demo` is separate from `mandimitra`.
- **Schema version:** Alembic head `20261210_0009`.
- **Honest demo provenance:** Seeded mandi prices (`is_demo = true`), pools, and collective orders are explicitly flagged as demo records. No live government mandi feeds, captured payments, or completed offline payouts are simulated (`payment_status = pending`, `payout_status = pending_settlement`).
- **Credentials safety:** Demo account phone identifiers and passwords are stored **only** in the gitignored local file `presentation/DEMO_ACCOUNTS.local.md` and supplied via `AGRIMART_DEMO_PASSWORD` at runtime. Never commit credentials or expose them in screenshots.

---

## Seeded Demonstration Dataset (`agrimart_presentation_demo`)

| Domain Entity | Count | Highlights |
| --- | ---: | --- |
| Users & Role Profiles | 6 | 2 Farmers (Lasalgaon Nashik, Barshi Solapur), 2 Buyers (Pune Wholesaler, Ahmednagar Processor), 1 Transporter (Nashik), 1 Demo Admin (Pune) |
| Crop Listings | 7 | Onion (Red Nasik), Tomato (Vaishali), Wheat (Lokwan), Soybean (JS-335), Cotton (Long Staple), Cabbage, Red Chilli — across Nashik, Solapur, Pune, and Ahmednagar |
| Mandis | 4 | Lasalgaon APMC, Pune Gultekdi APMC, Solapur APMC, Ahmednagar APMC |
| Mandi Price Records | 10 | Marked `is_demo = true` (`source = admin_entry`), with min <= modal <= max validation |
| Price Alerts | 2 | Active farmer target alerts for Onion (Lasalgaon) and Soybean (Pune) |
| Direct Marketplace Bids | 4 | Includes open unconverted bids feeding Buyer Demand Insights and an accepted/converted Onion bid |
| Group Selling Pools | 3 | `Open` (Nashik Fresh Crate Tomato Pool), `Bidding` (Sahyadri JS-335 Soybean Cluster), and `Order Created` (Nashik-Solapur Red Onion Collective) |
| Orders & Allocations | 2 | 1 individual farm order (`confirmed`) + 1 multi-farmer collective pool order (`MM-2026-000002`, `100 quintal`, deterministic 60/40 allocations totaling INR 2,42,000 in `pending` payment & `pending_settlement` payout state) |
| Multi-Origin Logistics | 1 | Delivery `DEL-2026-000001` assigned to `MH15TR8844` in `ready_for_pickup` state with append-only delivery history |

---

## Step 1: Start Infrastructure & Initialize `agrimart_presentation_demo`

Run from the repository root (`agritech/`):

### 1A. Start PostgreSQL 16 and Redis 7.4 via Docker Compose

```powershell
wsl -u root bash -c "cd '<wsl-repo-root>' && docker compose up -d postgres redis"
```

Wait until PostgreSQL reports healthy, then create (or recreate) **only** the isolated demo database:

```powershell
wsl -u root bash -c "docker exec agrimart-postgres psql -U mandimitra -d postgres -c 'DROP DATABASE IF EXISTS agrimart_presentation_demo;'"
wsl -u root bash -c "docker exec agrimart-postgres psql -U mandimitra -d postgres -c 'CREATE DATABASE agrimart_presentation_demo;'"
```

### 1B. Run Existing Alembic Migrations on `agrimart_presentation_demo`

```powershell
wsl -u root bash -c "docker run --rm --network host -e DATABASE_URL='postgresql+psycopg://mandimitra:mandimitra_dev_only@127.0.0.1:5432/agrimart_presentation_demo' -v '<wsl-repo-root>/backend:/src_backend:ro' agrimart-backend:latest bash -c 'cd /src_backend && python -m alembic -c /src_backend/alembic.ini upgrade head && python -m alembic -c /src_backend/alembic.ini current'"
```

Confirm the output ends with `20261210_0009 (head)`.

### 1C. Seed Demo Data Reproducibly

Set a demo-only password in the current PowerShell session (minimum 8 characters matching password policy) and execute `presentation/seed_demo.py`:

```powershell
$env:DATABASE_URL = "postgresql+psycopg://mandimitra:mandimitra_dev_only@127.0.0.1:5432/agrimart_presentation_demo"
$env:AGRIMART_DEMO_PASSWORD = "<your-local-demo-password>"
```

If running from the repository container image (recommended on Windows if local native `libpq` binaries are restricted by policy):

```powershell
wsl -u root bash -c "docker run --rm --network host -e DATABASE_URL='postgresql+psycopg://mandimitra:mandimitra_dev_only@127.0.0.1:5432/agrimart_presentation_demo' -e AGRIMART_DEMO_PASSWORD='<your-local-demo-password>' -v '<wsl-repo-root>/backend:/src_backend:ro' -v '<wsl-repo-root>/presentation:/src_pres:ro' agrimart-backend:latest bash -c 'PYTHONPATH=/src_backend python /src_pres/seed_demo.py'"
```

`seed_demo.py` refuses to execute unless the target database name contains `"demo"` or `"presentation"`. Local demo account identifiers used for login are recorded in gitignored `presentation/DEMO_ACCOUNTS.local.md`.

---

## Step 2: Run Agrimart Against the Demo Database

### Backend API (`http://127.0.0.1:8000`)

```powershell
wsl -u root bash -c "docker run --rm --name agrimart-demo-backend --network host -e DATABASE_URL='postgresql+psycopg://mandimitra:mandimitra_dev_only@127.0.0.1:5432/agrimart_presentation_demo' -e REDIS_URL='redis://127.0.0.1:6379/0' -e PAYMENT_MODE='test' -e PAYMENT_ALLOW_LIVE='false' -e CORS_ORIGINS='http://127.0.0.1:5173,http://localhost:5173' -v '<wsl-repo-root>/backend:/app:ro' agrimart-backend:latest uvicorn main:app --host 127.0.0.1 --port 8000"
```

### Frontend Dev Server (`http://127.0.0.1:5173`)

```powershell
$env:VITE_API_BASE_URL = "http://127.0.0.1:8000/api/v1"
Set-Location frontend
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Verify API readiness at `http://127.0.0.1:8000/api/v1/health/ready` (`{"status":"ready","database":"connected","redis":"connected",...}`) and open `http://127.0.0.1:5173/`.

---

## Step 3: Presentation Screenshots Inventory

All 14 genuine application screenshots in `presentation/screenshots/` were captured from the live Vite + FastAPI + PostgreSQL 16 + Redis 7.4 runtime at `1440x900` desktop (`01`–`12`, `14`) and `375x812` mobile (`13`):

1. `01-landing-page.png` — Public landing screen (clear unavailability state for live mandi feeds alongside demo pool preview)
2. `02-farmer-dashboard.png` — Farmer Farm Pulse dashboard with live crop inventory charts & counters
3. `03-buyer-dashboard.png` — Buyer workspace with active bids, live order progression, and supply metrics
4. `04-marketplace.png` — Agricultural Marketplace catalog with search, filters, and `DEMO DATA` crop badges
5. `05-crop-details.png` — Crop listing detail view (`Onion (Red Nasik)`) with bidding controls and producer summary
6. `06-mandi-intelligence.png` — Mandi Price Intelligence (`4` mandis, `10` `DEMO DATA` observations, trend/comparison charts, `2` price alerts)
7. `07-buyer-demand.png` — SQL-aggregated Buyer Demand & Market Discovery dashboard
8. `08-farmer-group-selling.png` — Farmer Collective Group Selling pools (`Open`, `Bidding`, `Order Created`)
9. `09-buyer-group-selling.png` — Buyer Group Pools discovery (`Sahyadri JS-335 Soybean Cluster`)
10. `10-collective-order.png` — Collective Pool Order `MM-2026-000002` with Harvest Journey & linked delivery
11. `11-admin-settlement.png` — Admin Group Pools & Manual Payout Settlements audit table (`Pending Settlement`)
12. `12-logistics.png` — Transporter Delivery workspace (`DEL-2026-000001`, multi-origin pickup, append-only audit timeline)
13. `13-mobile-view.png` — Responsive mobile view (`375x812`, zero horizontal overflow)
14. `14-marathi-interface.png` — Marathi (`मराठी`) localized interface (`गट विक्री (सामूहिक विक्री)`)

---

## Cleanup / Removal

Stop the demo backend and remove **only** the isolated demo database without touching `mandimitra`:

```powershell
wsl -u root bash -c "docker rm -f agrimart-demo-backend 2>/dev/null || true"
wsl -u root bash -c "docker exec agrimart-postgres psql -U mandimitra -d postgres -c 'DROP DATABASE IF EXISTS agrimart_presentation_demo;'"
```
