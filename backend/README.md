# MandiMitra Backend

FastAPI + SQLAlchemy 2.0 + PostgreSQL 16 + Alembic backend for **MandiMitra**.

## Prerequisites

- **Python 3.11+** (verified with Python `3.13.12`)
- **PostgreSQL 16** (local installation or via root [docker-compose.yml](../docker-compose.yml))

## Local Setup

1. Start PostgreSQL 16 via Docker Compose (from repository root):
   ```bash
   docker compose up -d
   ```
2. Create and activate the virtual environment in `backend/.venv/`:
   ```powershell
   python -m venv .venv
   ```
3. Install dependencies:
   ```powershell
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
4. Copy environment configuration and set your secrets:
   ```powershell
   copy .env.example .env
   ```
5. Run database migrations:
   ```powershell
   .venv\Scripts\python.exe -m alembic upgrade head
   ```
6. Start the API server:
   ```powershell
   .venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
   ```
7. Run tests:
   ```powershell
   .venv\Scripts\python.exe -m pytest -v
   ```

> **Windows Note:** Invoke tools via `.venv\Scripts\python.exe -m <tool>` (`alembic`, `uvicorn`, `pytest`) rather than `.venv\Scripts\*.exe` wrappers if Windows Application Control restricts unsigned venv shims.
