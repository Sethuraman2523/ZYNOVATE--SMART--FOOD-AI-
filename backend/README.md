# Zynovate FoodWise AI — Backend API

**Project Title:** Real-Time Dynamic Food Pricing & Surplus Clearance Engine  
**Domain:** AI and ML for Productivity and Sustainability  
**Scope:** Backend-only REST + WebSocket API built with Python 3.11+, FastAPI, PostgreSQL, SQLAlchemy 2.0, Pydantic v2, Alembic, APScheduler, Pandas, JWT + bcrypt, and Pytest.

> **Important:** This backend contains **no frontend code**, **no fake ML predictions**, **no fabricated pricing outputs**, and **no silent SQLite fallback** in production. When the external ML or Dynamic Pricing microservices are unconfigured or unreachable, endpoints return explicit `503 Service Unavailable` responses.

---

## Architecture & Folder Structure

```text
backend/
├── app/
│   ├── main.py                      # FastAPI entrypoint, CORS, error handlers, WebSocket /ws
│   ├── core/                        # Config, JWT/bcrypt security, RBAC permissions, logging, rate limit
│   ├── database/                    # SQLAlchemy 2.0 Base & PostgreSQL session factory
│   ├── models/                      # 17 normalized ORM tables with check/FK/unique constraints
│   ├── schemas/                     # Pydantic v2 request/response contracts
│   ├── routes/                      # 14 versioned REST routers under /api/v1/
│   ├── services/                    # Business logic, safety engine, scheduler, audit, analytics
│   ├── integrations/                # ML, Dynamic Pricing, and Telegram Bot HTTP clients
│   ├── utils/                       # UTC datetime & Decimal precision validators
│   └── websocket/                   # Real-time WebSocket connection & channel manager
├── alembic/                         # Database migration environment + 0001_initial_schema
├── scripts/seed_roles.py            # Seeds RBAC roles & optional bootstrap admin from env
├── tests/                           # Pytest suite
├── requirements.txt
├── .env.example
└── pytest.ini
```

---

## Quick Start (PostgreSQL Required)

### 1. Create virtual environment & install dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure environment variables

Copy `.env.example` to `.env` and fill in your PostgreSQL credentials and a strong random JWT secret:

```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Key variables:
- `DATABASE_URL` — e.g., `postgresql+psycopg://postgres:<PASSWORD>@localhost:5432/zynovate_foodwise`
- `TEST_DATABASE_URL` — e.g., `postgresql+psycopg://postgres:<PASSWORD>@localhost:5432/zynovate_foodwise_test`
- `JWT_SECRET_KEY` — minimum 32 random characters
- `CORS_ORIGINS` — comma-separated React frontend origins (default `http://localhost:3000,http://localhost:5173`)
- `ML_SERVICE_BASE_URL` / `ML_SERVICE_API_KEY` — external XGBoost/LightGBM demand prediction service
- `PRICING_SERVICE_BASE_URL` / `PRICING_SERVICE_API_KEY` — external pricing optimization service
- `TELEGRAM_ENABLED` / `TELEGRAM_BOT_TOKEN` — Telegram Bot API integration

### 3. Create PostgreSQL databases & run Alembic migrations

```sql
CREATE DATABASE zynovate_foodwise;
CREATE DATABASE zynovate_foodwise_test;
```

```powershell
alembic upgrade head
python scripts/seed_roles.py
```

### 4. Start the API server

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Interactive documentation:
- **Swagger UI:** `http://localhost:8000/docs`
- **ReDoc:** `http://localhost:8000/redoc`
- **OpenAPI JSON:** `http://localhost:8000/openapi.json`
- **Health Check:** `http://localhost:8000/health`

---

## Frontend Integration Contract (React Team)

### Base URL & Authentication

- REST prefix: `/api/v1`
- WebSocket stream: `ws://localhost:8000/ws?channel=<channel>` where `<channel>` is one of `all`, `inventory`, `sales`, `pricing`, `batches`, `donations`, `notifications`
- Send the JWT token in all protected requests:
  ```http
  Authorization: Bearer <access_token>
  Content-Type: application/json
  ```
- Roles: `ADMIN`, `STORE_MANAGER`, `STAFF`, `DONATION_PARTNER`

#### Login Example
`POST /api/v1/auth/login`
```json
{
  "email": "manager@store.com",
  "password": "StrongPassword123!"
}
```
Response (`200 OK`):
```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "expires_at": "2026-12-19T18:30:00Z",
  "user": {
    "id": 1,
    "email": "manager@store.com",
    "full_name": "Store Manager",
    "role": "STORE_MANAGER",
    "is_active": true,
    "notification_opt_in": true,
    "created_at": "2026-12-19T17:30:00Z"
  }
}
```

### Standardized Error Response Envelope

All errors follow a consistent structure:
```json
{
  "error": "HTTP_ERROR",
  "detail": {
    "code": "FOOD_SAFETY_VIOLATION",
    "message": "Operation blocked by food safety engine.",
    "reasons": ["Batch is expired and cannot be sold or donated."]
  },
  "status_code": 409,
  "timestamp": "2026-12-19T17:30:00Z"
}
```

### Key Endpoint Groups

| Group | Prefix | Highlights |
| --- | --- | --- |
| Auth | `/api/v1/auth` | `POST /register`, `POST /login`, `POST /logout`, `GET /me` |
| Users | `/api/v1/users` | `GET /me`, `PATCH /me`, `GET /roles`, `GET /`, `PATCH /{id}` |
| Categories | `/api/v1/categories` | Full CRUD + soft deactivate |
| Products | `/api/v1/products` | CRUD, search, category filter, sort, pagination, recall flag |
| Inventory | `/api/v1/inventory` | View stock, `/low-stock`, `/adjust`, `/movements`, threshold update |
| Batches | `/api/v1/batches` | Add batch, `/near-expiry`, `/expired`, `/{id}/safety`, `/{id}/verify`, `/{id}/mark-unsafe`, `/{id}/recall`, `/{id}/discard`, `/run-expiry-scan` |
| Sales | `/api/v1/sales` | Multi-item transactional sale, `/reports/by-product`, `/reports/summary` |
| Predictions | `/api/v1/predictions` | Request ML prediction, history, retrieve by ID |
| Dynamic Pricing | `/api/v1/pricing` | `/recommend`, `/{id}/approve`, `/{id}/reject`, `/manual`, `/history` |
| Surplus | `/api/v1/surplus` | `/assess`, `/eligible`, list & inspect history |
| Partners | `/api/v1/partners` | Register, list, update, `/{id}/verify` |
| Donations | `/api/v1/donations` | `/available`, create, `/request`, `/accept`, `/reject`, `/schedule`, `/collect`, `/handover`, `/cancel` |
| Notifications | `/api/v1/notifications` | List, `/send`, `/broadcast-partners`, `/{id}/read` |
| Analytics | `/api/v1/analytics` | `/overview` (measured/predicted/estimated), `/summary` (daily/weekly/monthly) |

### Sample Sale Request & Response

`POST /api/v1/sales`
```json
{
  "items": [{ "batch_id": 1, "quantity": "5.000" }],
  "payment_method": "CARD"
}
```
Response (`201 Created`):
```json
{
  "id": 12,
  "sale_number": "SALE-20261219173000-A1B2C3",
  "total_items": "5.000",
  "gross_amount": "500.00",
  "discount_amount": "150.00",
  "total_amount": "350.00",
  "markdown_revenue": "350.00",
  "payment_method": "CARD",
  "items": [
    {
      "product_id": 1,
      "batch_id": 1,
      "quantity": "5.000",
      "original_unit_price": "100.00",
      "applied_unit_price": "70.00",
      "discount_percentage": "30.00",
      "line_total": "350.00",
      "is_markdown": true
    }
  ]
}
```

### Real-Time WebSocket Events

Messages emitted on `/ws`:
- `inventory.updated`
- `sale.recorded`
- `price.approved`
- `batch.approaching_cutoff`
- `batch.expired`
- `donation.status_changed`
- `CUSTOMER_PROMO`, `NEAR_EXPIRY`, `SURPLUS_ALERT`, `DONATION_PARTNER_ALERT`, `DONATION_STATUS_UPDATE`, `SAFETY_ALERT`

---

## External Team Integration Contracts

### ML Demand Forecasting Service (`POST {ML_SERVICE_BASE_URL}{ML_SERVICE_PREDICT_PATH}`)

**Request:**
```json
{
  "product_id": 1,
  "batch_id": 1,
  "current_quantity": 20.0,
  "original_price": 100.0,
  "current_price": 100.0,
  "historical_sales": [{ "date": "2026-12-18", "quantity_sold": 12.0, "avg_price": 95.0 }],
  "hour_of_day": 17,
  "day_of_week": 5,
  "remaining_shelf_life_hours": 10.0,
  "prediction_horizon_hours": 6,
  "discount_history": []
}
```
**Expected Response:**
```json
{
  "predicted_demand": 8.0,
  "expected_surplus_quantity": 12.0,
  "prediction_horizon_hours": 6,
  "model_version": "xgb-v1.0.0",
  "prediction_timestamp": "2026-12-19T17:30:00Z"
}
```

### Dynamic Pricing Optimization Engine (`POST {PRICING_SERVICE_BASE_URL}{PRICING_SERVICE_OPTIMIZE_PATH}`)

**Request:**
```json
{
  "product_id": 1,
  "batch_id": 1,
  "predicted_demand": 8.0,
  "current_stock": 20.0,
  "original_price": 100.0,
  "current_price": 100.0,
  "remaining_shelf_life_hours": 10.0,
  "min_approved_price": 40.0,
  "max_discount_percent": 60.0
}
```
**Expected Response:**
```json
{
  "recommended_price": 65.0,
  "discount_percentage": 35.0,
  "expected_sales": 16.0,
  "expected_revenue": 1040.0,
  "expected_remaining_stock": 4.0,
  "optimization_timestamp": "2026-12-19T17:30:00Z",
  "rationale": "Maximizes expected revenue before cutoff."
}
```

---

## Testing

### Against PostgreSQL (recommended)
```powershell
pytest -v
```

### Isolated in-memory unit verification (when PostgreSQL credentials are not configured yet)
```powershell
$env:USE_SQLITE_FOR_UNIT_TESTS="1"
pytest -v
```

---

## Secure Initial Admin Creation

Public registration (`POST /api/v1/auth/register`) only permits non-privileged roles (`STAFF`, `DONATION_PARTNER`). To create the initial `ADMIN` user interactively (password is never echoed):

```powershell
python scripts/seed_roles.py --create-admin
```

Alternatively, supply `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` (min 12 chars) via environment variables and run `python scripts/seed_roles.py`.

---

## Production Deployment

### Docker Compose (FastAPI + PostgreSQL 18)

Ensure `backend/.env` has a strong `JWT_SECRET_KEY` (32+ random characters, no `CHANGE_ME` placeholder) and `POSTGRES_PASSWORD` is exported in your shell or `.env`, then run:

```powershell
cd backend
docker compose up --build -d
```

Check health: `curl http://localhost:8000/health`

### Production Environment Checklist

- `ENVIRONMENT=production` (enforces non-placeholder `JWT_SECRET_KEY >= 32` chars at startup)
- `DEBUG=false`
- `CORS_ORIGINS` restricted to exact frontend HTTPS domain(s)
- `RATE_LIMIT_ENABLED=true` (use a shared Redis store if scaling past 1 worker)
- Do **not** run Uvicorn with `--reload` in production; use a reverse proxy (Nginx/Caddy) with TLS
- Configure log rotation for JSON stdout logs

### PostgreSQL Backup & Restore

```powershell
# Create compressed backup in backend/backups/
.\scripts\backup_db.ps1

# Restore into a target database (requires explicit -ConfirmRestore)
.\scripts\restore_db.ps1 -BackupFile "backups\zynovate_foodwise_YYYYMMDD_HHMMSS.dump" -TargetDatabaseUrl "postgresql+psycopg://postgres:<PWD>@localhost:5432/<TARGET_DB>" -ConfirmRestore
```

### Continuous Integration

Automated PostgreSQL 18 CI workflow lives at [backend-ci.yml](../.github/workflows/backend-ci.yml). It runs migrations, seeds roles, validates downgrade/re-upgrade, and runs `pytest -v`.
