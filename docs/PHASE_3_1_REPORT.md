# MandiMitra — Phase 3.1 Security Remediation Report

**Date:** 2026-12-04  
**Phase:** Phase 3.1 — Security Remediation  
**Database Revision:** `20261204_0002 (head)` on PostgreSQL 16 (`mandimitra-postgres`)

---

## 1. Summary of Security Remediations Implemented

### 1.1 Database-Backed Refresh Token Management
- Added [`RefreshToken`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/models/auth.py) SQLAlchemy model (`refresh_tokens` table) storing:
  - `id` (UUID PK), `user_id` (FK -> `users.id ON DELETE CASCADE`), `token_hash` (SHA-256 hex digest, unique, never plaintext), `jti` (UUID, unique), `family_id` (UUID), timezone-aware `created_at`, `expires_at`, `revoked_at`, `reuse_detected_at`, `replaced_by_id` (self-referential FK `ON DELETE SET NULL`), and `revocation_reason`.
  - Indexes on `user_id`, `family_id`, and `expires_at`.
- Added reversible Alembic migration [20261204_0002_add_refresh_tokens.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/alembic/versions/20261204_0002_add_refresh_tokens.py) and upgraded live PostgreSQL 16 to `20261204_0002 (head)`.

### 1.2 Atomic Token Rotation & Replay Detection
- Updated [`refresh_user_tokens`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/auth_service.py) to:
  1. Strictly validate JWT signature, `exp`, `iss`, `aud`, `type == "refresh"`, UUID `sub`, and UUID `jti`.
  2. Query `RefreshToken` by SHA-256 `token_hash` with `SELECT ... FOR UPDATE` row-level locking on PostgreSQL.
  3. Reject unrecognized, expired, or inactive-user tokens cleanly.
  4. Detect reuse/replay (`stored.revoked_at is not None` or conditional update `rowcount != 1`), immediately revoking the entire `family_id` (`revocation_reason = "reuse_detected"`, `reuse_detected_at = now`), committing the revocation, and returning `401 REFRESH_TOKEN_REUSE_DETECTED`.
  5. Atomically insert the replacement token in the same `family_id` and conditionally revoke the old token (`WHERE id = stored.id AND revoked_at IS NULL`) with `replaced_by_id`.

### 1.3 Logout & Session Revocation
- Added `POST /api/v1/auth/logout` ([auth.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/v1/auth.py)) requiring a valid Bearer access token (`get_current_user`) + `RefreshRequest`, verifying ownership (`stored.user_id == current_user.id`), and revoking the session `family_id`.
- Added `POST /api/v1/auth/logout-all` to revoke all active refresh token families for the authenticated user.

### 1.4 Password Change Session Revocation
- Updated [`change_user_password`](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/services/profile_service.py) to revoke all active refresh token families (`reason="password_change"`) inside the same transaction when updating the Argon2id password hash, preserving `400 PASSWORD_UNCHANGED`.
- *Honest Scope Note:* Short-lived stateless access JWTs (`ACCESS_TOKEN_EXPIRE_MINUTES=30`) expire naturally rather than being server-side blocklisted; all refresh sessions are immediately revoked.

### 1.5 JWT, Admin CLI, Config & Frontend Hardening
- **JWT Hardening ([security.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/security.py), [deps.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/api/deps.py)):** Added `jti`, `iss` (`mandimitra-api`), and `aud` (`mandimitra-clients`), plus `options={"require": ["exp", "iat", "sub", "jti", "type", "iss", "aud"]}` and UUID `jti`/`sub` validation.
- **Admin CLI ([create_admin.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/seed/create_admin.py)):** Removed `--password` CLI flag to avoid shell-history exposure; uses `MANDIMITRA_ADMIN_PASSWORD` env var or interactive `getpass.getpass`, checks phone/email uniqueness, and never logs passwords/hashes.
- **Configuration & CORS ([config.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/core/config.py), [main.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/app/main.py)):** Enforced non-default `JWT_SECRET_KEY` in both `staging` and `production`; replaced wildcard CORS methods/headers with explicit allowlists (`GET, POST, PUT, PATCH, DELETE, OPTIONS` and `Authorization, Content-Type, Accept, Origin`).
- **Frontend Token Lifecycle ([client.ts](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/api/client.ts), [AuthContext.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/context/AuthContext.tsx), [ProfilePage.tsx](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/frontend/src/pages/shared/ProfilePage.tsx)):** Added `authFailureListener` to clear session & redirect on definitive refresh failure, guarded staggered concurrent 401s against re-submitting rotated refresh tokens, handled offline network errors without infinite loops, wired `logout()` to `POST /api/v1/auth/logout`, added `"Sign Out All Active Sessions"` button, and redirected to `/login` after password change. Documented `localStorage` XSS trade-off in `client.ts`.

---

## 2. Verification Results

- **Backend Pytest (`.venv\Scripts\python.exe -m pytest -v`):** **28 passed, 0 failed** (`8.95s`, 1 Starlette `anyio.abc.BlockingPortal` deprecation warning), including:
  - All 15 security remediation test requirements in [test_security_remediation.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_security_remediation.py)
  - Real PostgreSQL 16 concurrency & migration test ([test_postgres_concurrency.py](file:///c:/Users/Yash%20Deshmukh/OneDrive/Desktop/agritech/backend/tests/test_postgres_concurrency.py)) against an isolated `mandimitra_test_concurrency` database verifying `upgrade -> downgrade -> upgrade` and 4 concurrent refresh threads (1 winner, 3 `REFRESH_TOKEN_REUSE_DETECTED` rejections, entire family revoked).
  - All Phase 2/3 tests preserved and passing.
- **Database Alembic Check:** `alembic upgrade head` -> `20261204_0002 (head)` on live `mandimitra-postgres`.
- **Frontend Build (`npm run typecheck && npm run build`):** **Passed** (exit code `0`, `2044` modules transformed, `index-*.js` `209.01 kB`).
- **Live Browser E2E Verification (`http://localhost:5173/` -> `http://localhost:8000` -> `mandimitra-postgres`):**
  - Verified Buyer registration (`9780494325`), `RoleGuard` blocking Buyer from `/farmer/dashboard`, Buyer profile save & reload persistence, Password Change (`PUT /profile/password` + `POST /auth/logout` + redirect to `/login`), re-login with new password, and Sign Out (`POST /auth/logout` `200 OK`) with **0 `console.error`** and **0 uncaught page errors**.
