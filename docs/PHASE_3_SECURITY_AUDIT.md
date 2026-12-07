# MandiMitra — Phase 3 Security & Quality Audit (Updated Post-Phase 3.1 Remediation)

**Initial Audit Date:** 2026-12-04  
**Post-Remediation Update:** 2026-12-04 (Phase 3.1 Complete)  
**Scope:** Authentication, Authorization & User Profile Management (`backend/` + `frontend/`)

---

## Executive Summary

All critical and medium security findings from the initial Phase 3 audit have been remediated in **Phase 3.1** and verified via **28 passing pytest tests** (including isolated **PostgreSQL 16** concurrent `SELECT FOR UPDATE` rotation testing), Alembic migration `20261204_0002 (head)`, frontend `typecheck`/`build`, and live browser E2E testing.

---

## 1. Security Audit Matrix (Post-Remediation Status)

| # | Area | Initial Phase 3 Status | Post-Phase 3.1 Status | Remediation Evidence & Remaining Trade-Offs |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Refresh token storage, hashing, rotation & reuse prevention | **FAIL** | **PASS** | Added `refresh_tokens` table ([auth.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/auth.py), migration `20261204_0002`). Stores SHA-256 `token_hash` only. `refresh_user_tokens()` ([auth_service.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/auth_service.py)) uses `SELECT ... FOR UPDATE` + atomic conditional `UPDATE ... WHERE revoked_at IS NULL` and revokes the entire `family_id` on replay (`REFRESH_TOKEN_REUSE_DETECTED`). Verified under 4 concurrent threads against PostgreSQL 16. |
| 2 | Logout refresh token revocation | **FAIL / NOT IMPLEMENTED** | **PASS** | Implemented `POST /api/v1/auth/logout` (revokes presented token family after verifying user ownership) and `POST /api/v1/auth/logout-all` ([auth.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/auth.py)). Frontend `AuthContext.logout()` calls `/auth/logout` before clearing local state. |
| 3 | JWT signature, expiry, subject & token-type validation | **PASS** | **PASS (Hardened)** | Added `jti`, `iss` (`mandimitra-api`), and `aud` (`mandimitra-clients`) to `create_access_token` / `create_refresh_token` ([security.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/security.py)); `decode_token` requires `["exp", "iat", "sub", "jti", "type", "iss", "aud"]`; `get_current_user` ([deps.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/deps.py)) validates UUID `sub` and `jti` + DB `is_active`. |
| 4 | Backend RBAC on protected endpoints | **PASS** | **PASS** | `require_roles` enforces DB-loaded `User.role` on `/profile/farmer`, `/profile/buyer`; `get_current_user` protects `/auth/me`, `/auth/logout`, `/auth/logout-all`, `/profile`, `/profile/password`. *(Phase 4–10 stubs in `stubs.py` remain `501` placeholders until implemented.)* |
| 5 | Public admin registration impossible | **PASS** | **PASS** | `RegisterRequest.role` (`Literal["farmer", "buyer"]`) + `auth_service.register_user` (`403`) block public admin registration. |
| 6 | Admin CLI secret/log safety | **PASS** | **PASS (Hardened)** | [create_admin.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/seed/create_admin.py) removed `--password` CLI flag; reads `MANDIMITRA_ADMIN_PASSWORD` or interactive `getpass.getpass`, checks phone/email uniqueness, and logs only `id` and `phone`. |
| 7 | Profile endpoints IDOR / isolation | **PASS** | **PASS** | All `/profile*` endpoints scope strictly to `current_user.id`; `ProfileUpdateRequest` forbids role/verification/status mass assignment. |
| 8 | Password change verification & hashing | **PASS** | **PASS (Hardened)** | `change_user_password` ([profile_service.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/profile_service.py)) verifies `current_password` via Argon2id, blocks unchanged password (`400 PASSWORD_UNCHANGED`), re-hashes with Argon2id, and revokes all active refresh token families in the same transaction. *(Trade-off: stateless short-lived access JWTs expire naturally within `ACCESS_TOKEN_EXPIRE_MINUTES=30`.)* |
| 9 | Frontend token storage & concurrent 401 refresh | **PASS (Caveats)** | **PASS (Hardened; Trade-off Documented)** | [client.ts](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/api/client.ts) coalesces concurrent 401s via `refreshPromise`, skips re-refreshing if `getStoredAccessToken()` already rotated while in flight, handles offline network errors without looping, and triggers `authFailureListener` -> `AuthContext` sign-out on definitive rejection. *(Documented trade-off: `localStorage` remains exposed if XSS occurs; kept over cookies for Capacitor WebView compatibility.)* |
| 10 | CORS & environment config | **PASS** | **PASS (Hardened)** | [config.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/config.py) rejects short/default `JWT_SECRET_KEY` in both `staging` and `production`. [main.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/main.py) replaces wildcard methods/headers with explicit allowlists (`GET, POST, PUT, PATCH, DELETE, OPTIONS` and `Authorization, Content-Type, Accept, Origin`). |

---

## 2. Test Audit (Post-Phase 3.1)

- **Total Automated Pytest Functions:** **28 passed, 0 failed** (`8.95s` in `.venv/Scripts/python.exe -m pytest -v`).
- **New Coverage Added in Phase 3.1:**
  - `tests/test_security_remediation.py` (9 test functions): SHA-256 hash-only storage & atomic rotation, old-token reuse family revocation, manually revoked & expired refresh rejection, bad signature / malformed UUID `sub` rejection, `/auth/logout` & `/auth/logout-all`, password-change session revocation & `PASSWORD_UNCHANGED`, deactivated user refresh & existing-access-token rejection, `PUT /profile/buyer` & cross-role `403`, and `create_admin.py` secret-free output & uniqueness checks.
  - `tests/test_postgres_concurrency.py` (1 test function): Isolated PostgreSQL 16 database (`mandimitra_test_concurrency`) running Alembic `upgrade -> downgrade -> upgrade` and 4-thread concurrent `refresh_user_tokens` verifying `SELECT ... FOR UPDATE` allows only 1 winner and revokes the family on concurrent replay.
  - Updated `test_startup_and_config.py` (staging secret rejection + `/auth/logout` & `/auth/logout-all` OpenAPI routes), `test_models_and_constraints.py` (17 tables including `refresh_tokens`), and `test_migrations.py` (`refresh_tokens` migration check).
- **Remaining Acceptable Scope Limitations:**
  - Frontend unit tests (Vitest) are not yet configured; frontend token refresh, password-change redirect, and logout were verified via TypeScript `tsc --noEmit`, `vite build`, and live browser E2E execution.
  - Endpoint rate limiting on `/auth/login` and `/auth/register` is deferred to Phase 10 production hardening.
