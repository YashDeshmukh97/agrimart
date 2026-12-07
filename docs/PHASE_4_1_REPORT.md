# MandiMitra — Phase 4.1 Hardening Report
## Crop Lifecycle, Dashboard SQL Aggregation & Concurrency Safety

**Date:** 2026-12-04  
**Phase:** Phase 4.1 — Hardening Patch  
**Database:** PostgreSQL 16 (`mandimitra-postgres`, Alembic `20261204_0003 (head)`)

---

## 1. Issues Fixed

1. **Historical Soft-Archive Restoration Gap:**
   - Previously, `crop_listings.status = 'archived'` did not distinguish manually archived listings from listings soft-archived due to historical `bids`, `orders`, or `group_pool_members` records, allowing a historically archived listing without active orders/bids to transition `archived -> draft -> active`.
   - Fixed by adding `archive_reason` (`'manual' | 'historical_records' | 'admin_moderation'`) and `archived_at` (`TIMESTAMPTZ`) to `crop_listings`, enforcing historical locks, admin moderation locks, and remaining-quantity checks (`quantity > 0`) on restoration and publication.

2. **Dashboard Aggregation Scalability & Category Semantics:**
   - Previously, `get_farmer_dashboard_summary` loaded all farmer `CropListing` rows into Python to sum totals and category values, and `category_breakdown` mixed `draft`, `expired`, `sold`, `in_pool`, and `reserved` listings with `active` listings.
   - Replaced with PostgreSQL SQLAlchemy `COUNT`, `SUM`, `CASE`, `COALESCE`, and `GROUP BY` queries, and scoped `category_breakdown` strictly to `status = 'active'` listings so chart totals match `estimated_active_value` identically while preserving empty-state zero formatting (`Decimal("0.00")` / `Decimal("0.000")`).

3. **Concurrent Archive/Delete vs. Relation Creation Race:**
   - Without row-level locking on `crop_listings`, a concurrent `delete_crop_listing` or `update_crop_status(..., 'archived')` could race with incoming `Bid`, `Order`, or `GroupPoolMember` creation under PostgreSQL `READ COMMITTED`.
   - Added canonical parent-first row locking (`lock_crop_for_transaction` issuing `SELECT ... FROM crop_listings WHERE id = :id FOR UPDATE` with `populate_existing=True`).

---

## 2. Design Decisions

- **Archive Provenance Columns (`crop_listings`):**
  - Added nullable `archive_reason VARCHAR(40)` with `CHECK (archive_reason IS NULL OR archive_reason IN ('manual', 'historical_records', 'admin_moderation'))` and `archived_at TIMESTAMPTZ`.
  - Soft-archive via `DELETE /api/v1/crops/{crop_id}` sets `status = 'archived'`, `archive_reason = 'historical_records'`, and `archived_at = utc_now()`, preserving all historical `Bid`, `Order`, and `GroupPoolMember` rows untouched.
  - Manual archive via `PATCH /api/v1/crops/{crop_id}/status` sets `archive_reason = 'historical_records'` if any historical relation already exists on the listing, or `'manual'` if unreferenced.
  - Restoration (`archived -> draft`) succeeds only if `archive_reason` is not `'historical_records'` or `'admin_moderation'`, `_has_any_relations` is false, and `quantity > 0` (`409 HISTORICAL_LISTING_LOCKED`, `409 MODERATION_ARCHIVED_LOCKED`, or `409 CROP_QUANTITY_DEPLETED` otherwise).
  - Publishing (`draft`/`expired -> active`) also enforces `quantity > 0`.
  - [FarmerCropsPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/farmer/FarmerCropsPage.tsx) hides **Restore Draft** and shows a **Locked Archive** indicator for historical, moderated, or depleted archived rows.

- **PostgreSQL Row-Locking Protocol (Phase 4.1 & Future Phase 5+ Coordination):**
  - `lock_crop_for_transaction(db, crop_id)` in [crop_service.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/crop_service.py) acquires a single-row `FOR UPDATE` lock on `crop_listings` before inspecting `status`, `quantity`, or child tables (`bids`, `orders`, `group_pool_members`).
  - **PostgreSQL-specific behavior:** Under PostgreSQL `READ COMMITTED`, a transaction blocked on `FOR UPDATE` re-evaluates the updated committed row after lock acquisition, and subsequent `SELECT` statements against `bids`, `orders`, and `group_pool_members` see transactions committed prior to lock release. Locking only the target `crop_listings` row first establishes a strict parent -> child lock hierarchy, avoiding global table locks and lock-inversion deadlocks when Phase 5 bid/order/pool services adopt `lock_crop_for_transaction`. (SQLite treats `.with_for_update()` as a no-op during unit tests.)

- **SQL Aggregation & Active Chart Semantics:**
  - `get_farmer_dashboard_summary` executes 4 targeted SQL queries (`crop_listings` `CASE` counts/sum, `crop_listings` `status = 'active'` `GROUP BY category`, `bids`/`group_pool_members` counts + `orders` `CASE` aggregates, and `LIMIT 5` recent listings).
  - [FarmerDashboardPage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/farmer/FarmerDashboardPage.tsx) chart heading/subtitle updated to **Active Crop Inventory Value by Category** (`Computed in PostgreSQL from your active market-listed inventory`) without changing any response schema fields.

---

## 3. Migration Details

- **Revision:** `20261204_0003` ([20261204_0003_add_crop_archive_metadata.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/alembic/versions/20261204_0003_add_crop_archive_metadata.py))
- **Down Revision:** `20261204_0002`
- **Upgrade:** Adds `archive_reason`, `archived_at`, and `ck_crop_listings_archive_reason` via `batch_alter_table`, and backfills pre-existing `status = 'archived'` rows (`'historical_records'` when referenced by `bids`/`orders`/`group_pool_members`, `'manual'` otherwise).
- **Downgrade:** Cleanly drops `ck_crop_listings_archive_reason`, `archived_at`, and `archive_reason`.
- **Schema & API Docs Updated:** [DATABASE_SCHEMA.md](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docs/DATABASE_SCHEMA.md), [API_DOCUMENTATION.md](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docs/API_DOCUMENTATION.md), and [PHASE_4_REPORT.md](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/docs/PHASE_4_REPORT.md).

---

## 4. Verification & Build Results

- **Alembic Upgrade / Downgrade / Upgrade (Live PostgreSQL 16 `mandimitra`):**
  - `python -m alembic current` -> `20261204_0002`
  - `python -m alembic upgrade head` -> `20261204_0003`
  - `python -m alembic downgrade 20261204_0002` -> reverted cleanly
  - `python -m alembic upgrade head` -> `20261204_0003 (head)`
- **Backend Full Test Suite (`.\.venv\Scripts\python.exe -m pytest -v`):**
  - **34 passed, 0 failed** (`12.42s`):
    - Includes all Phase 2, Phase 3, Phase 3.1, and Phase 4 tests.
    - New regression suites in [test_crops_and_farmer_dashboard.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_crops_and_farmer_dashboard.py) (manual archive -> draft -> active, historical completed order/bid/pool soft-archive restoration lock & record preservation, zero-quantity depletion guards, moderation archive lock, empty dashboard zeros, and active-only category breakdown SQL accuracy).
    - Isolated PostgreSQL 16 (`mandimitra_test_concurrency`) concurrency tests in [test_postgres_concurrency.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_postgres_concurrency.py) verifying migration reversibility, deterministic `SELECT ... FOR UPDATE` blocking between `delete_crop_listing` and `Bid` insertion, simultaneous barrier races against `GroupPoolMember` and `Bid` creation, and PostgreSQL SQL aggregation accuracy.
- **Frontend Typecheck & Production Build (`npm run typecheck; npm run build`):**
  - **Passed** (`tsc --noEmit` + `vite build`, exit code `0`, `2045` modules transformed, built in `5.81s`).
- **Live Browser Regression (`http://localhost:5173/` -> `http://127.0.0.1:8000` -> PostgreSQL 16):**
  - Registered Farmer (`Kisan Patil`, `9681111041`), verified empty dashboard (`0` lots, `₹0`), created active `Onion` (`20 quintal @ ₹2,200`) and draft `Wheat` (`10 quintal @ ₹2,800`), archived `Onion` -> verified **Restore Draft** (not `Locked Archive`) -> restored to `Draft` -> published back to `Active`, reloaded `/farmer/dashboard` and confirmed `Active Crop Lots = 1`, `Draft Listings = 1`, `Est. Active Value = ₹44,000`, `Vegetables`-only active category bar chart, and **0 console errors**.

---

## 5. Known Limitations

- Phase 5 buyer marketplace, bidding, group-pool join, and order APIs are not implemented yet; Phase 5 services must invoke `crop_service.lock_crop_for_transaction(db, crop_id)` before reading/mutating listing state or inserting child rows to preserve the parent-first concurrency guarantee tested in `test_postgres_concurrency.py`.
- `incoming_open_bids` currently counts direct listing-targeted open bids (`Bid.listing_id == CropListing.id`); pool-level open bid metrics belong to Phase 6/7 Group Selling & Bidding.
