
# LEASYT 2.0 — Backend

FastAPI + SQLAlchemy 2.x + MySQL backend for **LEASYT: An Online Rental Platform**.

## Prerequisites

- Python 3.12 or compatible version
- MySQL 8.0+ for database operations

## 1. Create a Virtual Environment

Open PowerShell inside the Backend directory:

```powershell
python -m venv .venv
.venv\Scripts\activate
```

## 2. Install Dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 3. Configure Environment

Copy the example file:

```powershell
Copy-Item .env.example .env
```

Update `.env` with your MySQL credentials when ready.

Create the database in MySQL:

```sql
CREATE DATABASE leasyt_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

## 4. Database Migrations

Alembic is already configured.

After adding SQLAlchemy models:

```powershell
alembic revision --autogenerate -m "initial_schema"
alembic upgrade head
```

Check the current migration:

```powershell
alembic current
```

## 5. Start the API

```powershell
uvicorn app.main:app --reload
```

API: http://127.0.0.1:8000

Swagger documentation: http://127.0.0.1:8000/docs

Health check: http://127.0.0.1:8000/health

Database health: http://127.0.0.1:8000/api/v1/health/db

## 6. Run Tests

```powershell
python -m pytest
```
