# External Service Integration Contracts — Zynovate FoodWise AI

This document defines the exact HTTP/JSON contracts between the **Zynovate FoodWise AI Backend** and independently developed team components.

> **No-Fake-Fallback Policy:** The backend never invents predictions, pricing recommendations, or Telegram deliveries. When an external service is unconfigured or unavailable, the backend returns an explicit error status (`502`, `503`, `504`) or records `SKIPPED_DISABLED` / `FAILED` delivery status in PostgreSQL.

---

## 1. ML Demand Forecasting Service (XGBoost / LightGBM)

### Configuration (`.env`)
```env
ML_SERVICE_ENABLED=true
ML_SERVICE_BASE_URL="http://localhost:8001"
ML_SERVICE_PREDICT_PATH="/predict"
ML_SERVICE_API_KEY=""
ML_SERVICE_TIMEOUT_SECONDS=10.0
```

### Request Contract
- **Method & Path:** `POST {ML_SERVICE_BASE_URL}{ML_SERVICE_PREDICT_PATH}`
- **Headers:**
  - `Content-Type: application/json`
  - `Accept: application/json`
  - `Authorization: Bearer {ML_SERVICE_API_KEY}` (sent only when `ML_SERVICE_API_KEY` is non-empty)

```json
{
  "product_id": 1,
  "batch_id": 10,
  "current_quantity": 20.0,
  "original_price": 100.0,
  "current_price": 100.0,
  "historical_sales": [
    { "date": "2026-12-18", "quantity_sold": 12.0, "avg_price": 95.0 },
    { "date": "2026-12-19", "quantity_sold": 9.0, "avg_price": 100.0 }
  ],
  "hour_of_day": 15,
  "day_of_week": 6,
  "remaining_shelf_life_hours": 8.5,
  "prediction_horizon_hours": 6,
  "discount_history": [
    {
      "timestamp": "2026-12-18T17:00:00+00:00",
      "previous_price": 100.0,
      "new_price": 75.0,
      "discount_percentage": 25.0
    }
  ]
}
```

### Expected Response Contract (`200 OK`)
All fields below are strictly validated by Pydantic v2 (`MLPredictionResponse`):

```json
{
  "predicted_demand": 7.5,
  "expected_surplus_quantity": 12.5,
  "prediction_horizon_hours": 6,
  "model_version": "xgb-v1.0.0",
  "prediction_timestamp": "2026-12-20T04:50:00Z",
  "metadata": { "confidence": 0.86 }
}
```

| Field | Type | Validation |
| --- | --- | --- |
| `predicted_demand` | number / decimal | Required, `>= 0` |
| `expected_surplus_quantity` | number / decimal | Required, `>= 0` |
| `prediction_horizon_hours` | integer | Required, `> 0` |
| `model_version` | string | Required, non-empty |
| `prediction_timestamp` | ISO-8601 datetime | Required |
| `metadata` | object / null | Optional |

### Backend Error Mapping
| Condition | Backend HTTP Status | `detail.code` |
| --- | --- | --- |
| `ML_SERVICE_ENABLED=false` or `ML_SERVICE_BASE_URL` empty | `503` | `ML_SERVICE_UNAVAILABLE` |
| Connection error / unreachable | `503` | `ML_SERVICE_UNAVAILABLE` |
| Upstream HTTP `>= 500` | `503` | `ML_SERVICE_UNAVAILABLE` |
| Request timeout (`> ML_SERVICE_TIMEOUT_SECONDS`) | `504` | `ML_SERVICE_UNAVAILABLE` |
| Upstream HTTP `4xx`, invalid JSON, or schema mismatch | `502` | `ML_SERVICE_UNAVAILABLE` |

---

## 2. Dynamic Pricing Optimization Engine (Integrated — `backend/dynamic_pricing/`)

### Source & Standalone Run Command
Member 4's engine is placed at `backend/dynamic_pricing/` (core logic uses Python stdlib only; FastAPI wrapper uses `dynamic_pricing/requirements.txt`).
```powershell
cd backend
.\.venv\Scripts\uvicorn.exe dynamic_pricing.api_interface:app --host 127.0.0.1 --port 8002
```

### Configuration (`.env`)
```env
PRICING_SERVICE_ENABLED=true
PRICING_SERVICE_BASE_URL="http://127.0.0.1:8002"
PRICING_SERVICE_OPTIMIZE_PATH="/api/v1/pricing/recommend"
PRICING_SERVICE_API_KEY=""   # Not required by dynamic_pricing standalone service
PRICING_SERVICE_TIMEOUT_SECONDS=10.0
```

### Endpoints
- **Health check:** `GET http://127.0.0.1:8002/api/v1/pricing/health`
- **Price recommendation:** `POST http://127.0.0.1:8002/api/v1/pricing/recommend`
- **API key required:** **No** (internal service; optional `Authorization: Bearer` header supported if placed behind a gateway).

### Request Contract (Member 4 `dynamic_pricing` Schema)
`app/integrations/pricing_client.py` automatically adapts internal backend fields to this exact schema when `PRICING_SERVICE_OPTIMIZE_PATH` ends with `/pricing/recommend`:

```json
{
  "product_name": "Sourdough Bread Loaf",
  "original_price": 100.0,
  "cost_price": 50.0,
  "available_stock": 100,
  "expiry_datetime": "2026-12-21 12:00:00",
  "predicted_demand": 50.0,
  "current_time": "2026-12-20 12:00:00",
  "safe_cutoff_hours": 4.0,
  "discount_percentages": [0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50],
  "product_id": "1"
}
```

### Response Contract (`200 OK` — Live Verified Output)
```json
{
  "product_name": "Sourdough Bread Loaf",
  "original_price": 100.0,
  "cost_price": 50.0,
  "recommended_selling_price": 90.0,
  "discount_percentage": 10.0,
  "available_stock": 100,
  "predicted_demand": 50,
  "expected_surplus_quantity": 50,
  "expected_sales": 58,
  "expected_revenue": 5220.0,
  "expected_profit": 2320.0,
  "remaining_stock_after_pricing": 42,
  "remaining_expiry_time": "1d 0h",
  "remaining_safe_selling_time": "20h",
  "food_safety_status": "SAFE",
  "selling_status": "SELL",
  "demand_source": "direct_input",
  "reason": "Product is SAFE to sell (1d 0h until expiry, 20h remaining until 4.00h safety cutoff). Baseline surplus of 50 unit(s) detected (stock: 100, predicted demand: 50). Applying a 10% discount to 90.00 maximizes expected revenue (5220.00) with estimated sales of 58 unit(s) and 42 remaining."
}
```

### Pricing Algorithm & Safety Rules (`dynamic_pricing/config.py` + `pricing_engine.py`)
- **Candidate discounts:** `[0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50]` (filtered to `<= product.max_discount_percent` by backend adapter).
- **Minimum price floor:** Any candidate `< cost_price` (mapped from `min_approved_price`) is rejected.
- **Maximum price rule:** `recommended_selling_price <= original_price`.
- **Linear elasticity model (`PRICE_ELASTICITY_FACTOR = 1.5`):** `estimated_demand = predicted_demand * (1 + (discount_percent / 100) * 1.5)`.
- **Objective:** Highest `expected_revenue`, tie-break by lowest `remaining_stock`, then lowest `discount_percentage`.
- **Food safety hard gate (`DEFAULT_SAFE_CUTOFF_HOURS = 4.0`):** `remaining_seconds <= 0` → `EXPIRED / DO_NOT_SELL`; `remaining_hours <= safe_cutoff_hours` → `UNSAFE / DO_NOT_SELL` (backend raises `409 PRICING_ENGINE_BLOCKED`).

### Backend Safety & Pricing Boundary Enforcement
Before storing or approving any recommendation:
1. **Food Safety Engine** checks that the batch is NOT expired, past safe selling cutoff, recalled, unsafe, or unverified (`409 FOOD_SAFETY_VIOLATION`; approval attempt automatically logs `AUTO_BLOCKED_SAFETY`).
2. `recommended_price >= product.min_selling_price` (otherwise `422`).
3. `recommended_price <= batch.original_price` (otherwise `422`).
4. Computed discount `<= product.max_discount_percent` (otherwise `422`).

### Backend Error Mapping
| Condition | Backend HTTP Status | `detail.code` |
| --- | --- | --- |
| Pricing engine blocks (`UNSAFE`, `EXPIRED`, `OUT_OF_STOCK`) | `409` | `PRICING_ENGINE_BLOCKED` |
| `PRICING_SERVICE_ENABLED=false` or `PRICING_SERVICE_BASE_URL` empty | `503` | `PRICING_SERVICE_UNAVAILABLE` |
| Connection error / unreachable / upstream `>= 500` | `503` | `PRICING_SERVICE_UNAVAILABLE` |
| Request timeout | `504` | `PRICING_SERVICE_UNAVAILABLE` |
| Upstream `4xx`, invalid JSON, or schema mismatch | `502` | `PRICING_SERVICE_UNAVAILABLE` |

---

## 3. Telegram Bot Notification API

### Configuration (`.env`)
```env
TELEGRAM_ENABLED=false
TELEGRAM_BOT_TOKEN=""
TELEGRAM_DEFAULT_CHAT_ID=""
TELEGRAM_API_BASE_URL="https://api.telegram.org"
TELEGRAM_TIMEOUT_SECONDS=10.0
```

### Dispatch Behavior
- **Target API:** `POST {TELEGRAM_API_BASE_URL}/bot{TELEGRAM_BOT_TOKEN}/sendMessage`
- **Recipient resolution order:**
  1. `User.telegram_chat_id` (when `recipient_user_id` is set)
  2. `DonationPartner.telegram_chat_id` (when `recipient_partner_id` is set)
  3. `TELEGRAM_DEFAULT_CHAT_ID` (only for store-level alerts where both recipient IDs are omitted)
- **Opt-in enforcement:** For `CUSTOMER_PROMO` and `DONATION_PARTNER_ALERT`, if `notification_opt_in=false`, delivery is skipped and recorded as `SKIPPED_OPT_OUT`.
- **Disabled / missing token:** Delivery is skipped and recorded as `SKIPPED_DISABLED` (no crash, no fake `SENT` status).
- **Failure handling:** Timeout, network error, invalid JSON, `ok: false`, and non-200 HTTP errors are persisted with `delivery_status="FAILED"` and sanitized `error_message` (the bot token and URL are never written to logs, DB, or responses).
