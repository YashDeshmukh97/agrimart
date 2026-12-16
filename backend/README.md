# Agrimart Backend

FastAPI + SQLAlchemy 2.0 + PostgreSQL 16 + Redis 7.4 + Alembic backend for **Agrimart**.

## Prerequisites

- **Python 3.11+** (verified with Python `3.13.12`)
- **PostgreSQL 16** and **Redis 7.4** (local installation or via root [docker-compose.yml](../docker-compose.yml))

## Local Setup

1. Start only PostgreSQL 16 and Redis 7.4 via Docker Compose (from repository root — running `docker compose up -d` without service names starts all 4 services including the containerized backend on port `8000`):
   ```powershell
   docker compose -f docker-compose.yml up -d postgres redis
   ```
2. Create the virtual environment in `backend/.venv/`:
   ```powershell
   cd backend
   python -m venv .venv
   ```
3. Install dependencies:
   ```powershell
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
4. Copy environment configuration and set your local values:
   ```powershell
   Copy-Item .env.example .env
   ```
5. Run database migrations (current head: `20261210_0009`):
   ```powershell
   .venv\Scripts\python.exe -m alembic upgrade head
   ```
6. Optionally create an admin user:
   ```powershell
   .venv\Scripts\python.exe -m app.seed.create_admin
   ```
7. Start the API server:
   ```powershell
   .venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
   ```
8. Run the SQLite-backed unit/integration suite:
   ```powershell
   $env:RATE_LIMIT_BACKEND = "memory"
   .venv\Scripts\python.exe -m pytest --ignore=tests/test_postgres_concurrency.py -v
   ```

> **Windows Note:** Invoke tools via `.venv\Scripts\python.exe -m <tool>` (`alembic`, `uvicorn`, `pytest`) rather than `.venv\Scripts\*.exe` wrappers if Windows Application Control restricts unsigned venv shims.
