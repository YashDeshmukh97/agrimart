# Agrimart Windows Launcher

Interactive PowerShell 5.1 terminal launcher for managing the local **Agrimart** Docker Compose stack (`postgres`, `redis`, `backend`, and `frontend`).

> **Scope & Security Notice:** This launcher is strictly a **local development / local staging management tool**. It does **not** manage remote cloud infrastructure, DNS, TLS certificate issuance, or live Razorpay production credentials.

---

## 1. Prerequisites

- **Windows 11** (or Windows 10) with **Windows PowerShell 5.1** (`powershell.exe`).
- **Docker Desktop for Windows** with the **WSL2 backend** enabled and `docker compose` v2 installed.
- **Git** (optional, required only if checking repository status or pulling updates from a configured trusted remote).

---

## 2. First-Time Setup

1. Ensure the project root contains `.env.example`, `backend/.env.example`, `frontend/.env.example`, `docker-compose.yml`, and optional customized `.env` (for staging tests, copy `.env.example` to `.env` and populate non-default secrets; never commit `.env`).
2. Optional: Copy `launcher/config.example.json` to `launcher/config.json` (gitignored) to adjust timeouts, backup directory, or log tail length. Never place passwords or tokens in `launcher/config.json`.
3. Double-click **`launcher\Agrimart.bat`** (or run `powershell.exe -ExecutionPolicy Bypass -File launcher\Agrimart-Launcher.ps1`).

---

## 3. Launcher Menu Features

1. **Launch Agrimart (`Launch`)**
   - Verifies Windows host, Docker CLI, Docker Engine (`docker info`), Docker Compose v2, required project files, and valid `docker compose config -q`.
   - Starts Docker Desktop automatically if installed and stopped, then waits cleanly for Docker Engine readiness.
   - Starts PostgreSQL 16, Redis 7.4, runs Alembic migrations (`upgrade head`), and waits for `http://127.0.0.1:8000/api/v1/health/ready` (`HTTP 200`), `http://localhost:8080/`, and `http://localhost:8080/api/v1/health/ready`.
   - Displays URLs cleanly and optionally opens `http://localhost:8080` in your browser.
2. **Stop Agrimart (`Stop`)**
   - Runs `docker compose stop` so **named database volumes (`mandimitra_pgdata`) and all PostgreSQL user data remain preserved**. Never runs `docker compose down -v`.
3. **Restart Agrimart (`Restart`)**
   - Safely restarts existing containers (`docker compose restart`) without rebuilding images and re-verifies health and HTTP readiness probes.
4. **Check Application Status (`Status`)**
   - Displays Docker Engine, Docker Compose, PostgreSQL, Redis, Backend, Frontend health states (`Healthy`, `Running`, `Starting`, `Unhealthy`, `Stopped`), current Alembic revision, environment (`development`/`staging`/`production`), payment mode (`test`), and active URLs without exposing any secrets.
5. **Update Agrimart (`Update`)**
   - Inspects Git branch, commit, version (`VERSION`), remote configuration, dirty/untracked files, and last recorded update timestamp.
   - **Stops safely** if the working tree has uncommitted changes (lists dirty files; never runs `git reset --hard` or discards local work).
   - If no Git remote is configured, explains manual remote configuration (`git remote add origin <url>`) and offers a safe local rebuild + DB migration with pre-rebuild PostgreSQL backup.
   - If a trusted remote is configured and the tree is clean, previews incoming commits, confirms with the user, backs up PostgreSQL, pulls cleanly (`--ff-only`), rebuilds images, runs migrations, and verifies readiness.
6. **View Application Logs (`Logs`)**
   - Filter by All services, Backend, Frontend, PostgreSQL, or Redis; view tail or follow live (`Ctrl+C` to stop). Automatically redacts database credentials, Redis URLs, JWT secrets, Bearer tokens, and Razorpay keys.
7. **Backup Database (`Backup`)**
   - Runs `pg_dump -Fc -Z 9` inside the PostgreSQL container, saves timestamped `backups/agrimart_<db>_<timestamp>.dump` + `.sha256` checksum without exposing `PGPASSWORD` or overwriting existing dumps.
8. **Restore Database (`Restore`)**
   - Lists available `.dump` backups, verifies SHA-256 checksum and archive integrity, requires typing **`RESTORE`**, takes an automatic pre-restore safety backup first, pauses backend cleanly during restore, restores, restarts backend, and verifies `/api/v1/health/ready`.
9. **Open Website (`OpenWeb`)**
   - Opens `http://localhost:8080` in your default browser.
10. **Open API Documentation (`OpenDocs` — development/test only)**
    - Shown only when `APP_ENV` is `development` or `test` (`production` disables `/docs`).
11. **Create or Remove Desktop Shortcut (`Shortcut`)**
    - Runs `launcher/Create-Desktop-Shortcut.ps1` (no admin rights required) to create or remove Desktop shortcut **`Agrimart.lnk`** pointing cleanly to `launcher\Agrimart.bat`.

---

## 4. Troubleshooting

- **Docker Build Fails with `x509: certificate signed by unknown authority`:**
  Docker Desktop is routing registry pulls through a proxy whose root CA is not trusted inside its Linux VM. Disable manual proxy in *Docker Desktop -> Settings -> Resources -> Proxies* or import your trusted corporate root CA. Never bypass TLS verification.
- **Port `8080` or `5432` Already in Use:**
  Run option `4` to inspect running containers or stop conflicting local services listening on those ports.
- **Dirty Git Tree Blocks Remote Update:**
  Commit, stash (`git stash`), or copy local modifications elsewhere before updating.
