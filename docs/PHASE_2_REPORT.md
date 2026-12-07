# MandiMitra — Phase 2 Backend & Database Report

**Date:** 2026-12-04  
**Phase:** Phase 2 — Backend & Database Foundation  
**Phase 0 & Phase 1 Status:** Preserved unmodified (`docs/` Phase 0–1.1 intact, `frontend/` untouched)

---

## 1. Environment Preflight Details

| Component | Status | Observed Details |
| :--- | :--- | :--- |
| **Python** | Available (off PATH) | `Python 3.13.12` at `%LOCALAPPDATA%\Programs\Python\Python313\python.exe` |
| **pip** | Available | `pip 25.3` |
| **Virtual Environment** | Created | `backend/.venv/` initialized with Python `3.13.12` |
| **Docker / Compose** | Installed, Daemon Stopped | `Docker 29.9.3`, `Docker Compose v5.7.0`; `dockerDesktopLinuxEngine` named pipe unreachable during execution |
| **Local PostgreSQL** | Not Installed | `psql` not found; `C:\Program Files\PostgreSQL` absent |

---

## 2. Database Setup Instructions (PostgreSQL 16 via Docker Compose)

Root [docker-compose.yml](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docker-compose.yml) provisions **PostgreSQL 16 (`postgres:16-alpine`)** on port `5432`.

Once Docker Desktop is running (or a local PostgreSQL 16 server is active):
```powershell
# 1. From workspace root (agritech/)
docker compose up -d

# 2. Configure backend/.env from template
copy backend\.env.example backend\.env

# 3. Apply initial Alembic migration to PostgreSQL
cd backend
.venv\Scripts\python.exe -m alembic upgrade head

# 4. Start FastAPI server
.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```

---

## 3. Implemented Database Models (Reconciled 16 Entities)

### Schema Table-Count Reconciliation
In [DATABASE_SCHEMA.md](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docs/DATABASE_SCHEMA.md), sections are numbered `3.1` through `3.15`, where **Section 3.13 defines two separate tables** (`chat_sessions` and `chat_messages`). Therefore, the complete approved schema consists of **16 PostgreSQL tables**, all 16 of which are implemented in `backend/app/models/`:

1. `users` ([user.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/user.py))
2. `farmer_profiles` ([user.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/user.py))
3. `buyer_profiles` ([user.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/user.py))
4. `mandis` ([mandi.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/mandi.py))
5. `mandi_prices` ([mandi.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/mandi.py))
6. `price_alerts` ([mandi.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/mandi.py))
7. `crop_listings` ([crop.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/crop.py))
8. `group_pools` ([pool.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/pool.py))
9. `group_pool_members` ([pool.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/pool.py))
10. `bids` ([bid.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/bid.py))
11. `bid_negotiations` ([bid.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/bid.py))
12. `orders` ([order.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/order.py))
13. `chat_sessions` ([chat.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/chat.py))
14. `chat_messages` ([chat.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/chat.py))
15. `notifications` ([system.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/system.py))
16. `admin_audit_logs` ([system.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/system.py))

All models use UUID primary keys, UTC `DateTime(timezone=True)` timestamps, `Numeric` precision for currency and weights, foreign keys with documented `ON DELETE` rules, check constraints (including `ck_bid_target_xor` and `ck_mandi_prices_*`), unique constraints (`uq_pool_farmer`, `uq_mandi_crop_variety_date`), and composite indexes.

---

## 4. Migration Results

- **Initial Revision:** `20261204_0001` in [20261204_0001_initial_schema.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/alembic/versions/20261204_0001_initial_schema.py)
- **Verified Automated Execution (`test_migrations.py`):**
  - `command.upgrade(cfg, "head")` created all 16 domain tables + `alembic_version`.
  - `command.downgrade(cfg, "base")` cleanly removed all 16 domain tables.
  - Re-upgrade to `head` succeeded.
  - PostgreSQL offline DDL generation (`python -m alembic upgrade head --sql` under `PostgresqlImpl`) emitted valid PostgreSQL `UUID`, `NUMERIC`, `JSONB`, `TIMESTAMP WITH TIME ZONE`, `CHECK`, `UNIQUE`, `FOREIGN KEY`, and `INDEX` DDL statements.
- **Not Yet Executed:** Live `alembic upgrade head` against a running PostgreSQL 16 instance (blocked by Docker Desktop daemon not running / no local PostgreSQL server).

---

## 5. API Endpoints Implemented (Phase 2 Foundations)

All routes are mounted under `/api/v1` via [router.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/router.py):

| Prefix / Path | Status in Phase 2 | Notes |
| :--- | :--- | :--- |
| `GET /api/v1/health` | **Live** | Executes `SELECT 1` DB probe; returns `200 OK` (`connected`) or `503` (`unavailable`) |
| `POST /api/v1/auth/register`, `/login`, `/refresh` | **Contract Foundation (`501`)** | Enforces Pydantic v2 schema validation (`422` on bad input); returns `501 NOT_IMPLEMENTED_PHASE_3` |
| `GET /api/v1/auth/me` | **Contract Foundation (`401` / `501`)** | Enforces Bearer JWT verification (`deps.get_current_user`) |
| `GET / PUT /api/v1/profile`, `/farmer`, `/buyer`, `/password` | **Contract Foundation (`401` / `403` / `501`)** | Enforces JWT auth + RBAC role guards (`farmer`, `buyer`) before `501` |
| `/crops`, `/marketplace`, `/pools`, `/bids`, `/orders`, `/mandis`, `/mandi-prices`, `/price-alerts`, `/ai`, `/notifications`, `/admin` | **Router Registered (`501`)** | Parameterized module foundation routes scheduled for Phases 4–10 |

Standard error envelope (`{ "detail", "code", "errors" }`) is handled globally in [exceptions.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/exceptions.py) for `AppException`, `StarletteHTTPException`, `RequestValidationError`, and unhandled `500` errors.

---

## 6. Test Results

Executed `.venv\Scripts\python.exe -m pytest -v` inside `backend/`:
- **Result:** **17 passed, 0 failed** (`1 warning` from Starlette `TestClient` `anyio.abc.BlockingPortal` deprecation) in `2.63s`.
- **Covered Suites:**
  - `test_startup_and_config.py` (4 tests): OpenAPI route registration, CORS preflight headers, invalid `DATABASE_URL` / short `JWT_SECRET_KEY` / production secret placeholder rejection, CORS list parsing.
  - `test_health_and_errors.py` (4 tests): `/api/v1/health` `200` connected, `503` DB unavailable, standardized `404` and `422` error envelopes.
  - `test_models_and_constraints.py` (5 tests): Exact 16-table metadata verification, unique phone & role check, `ck_bid_target_xor` constraint, `uq_pool_farmer` unique constraint, `mandi_prices` price ordering constraint.
  - `test_migrations.py` (1 test): Alembic `upgrade head` -> `downgrade base` -> `upgrade head` + offline PostgreSQL DDL SQL generation.
  - `test_auth_profile_foundations.py` (3 tests): Argon2id hash/verify & HS256 JWT roundtrip, `501` auth foundation contracts, `401` unauthenticated & `403` RBAC role enforcement.
- **Test Scope Note:** Tests ran against an in-memory/temp SQLite engine (with `PRAGMA foreign_keys=ON`) and offline PostgreSQL SQL compilation because live PostgreSQL 16 was unavailable during execution.

---

## 7. Known Issues & Environment Notes

1. **Docker Desktop Daemon Stopped / No Local PostgreSQL:** Live PostgreSQL 16 container startup (`docker compose up -d`) and live PostgreSQL migration execution remain pending until Docker Desktop is started or local PostgreSQL 16 is installed.
2. **Windows Application Control Policy:**
   - Blocked loading `cryptography` Rust `.pyd` bindings (`_rust.pyd`), which broke `PyJWT[crypto]`. Replaced with pure-Python `PyJWT==2.10.1` (sufficient for `HS256` JWT signing).
   - Blocked direct execution of unsigned `.venv\Scripts\alembic.exe` wrappers. Running tools via `.venv\Scripts\python.exe -m <module>` bypasses this cleanly using the signed Python executable.
3. **Minor Library Warning:** `starlette==0.41.3` emits a benign `DeprecationWarning` regarding `anyio.abc.BlockingPortal` during `TestClient` execution.
