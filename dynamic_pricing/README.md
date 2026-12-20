# Zynovate – Dynamic Pricing and Food Safety Engine

**Owner:** Member 4 – Algorithm Lead  
**Module Path:** `dynamic_pricing/`  
**Python Compatibility:** Python 3.9+

An independent, modular, and fully tested Python engine that validates food safety before recommending optimal discount prices based on stock, cost price, expiry window, and ML-predicted demand (ready for XGBoost API integration).

---

## Project Structure

```text
dynamic_pricing/
├── __init__.py             # Public package exports for easy reuse
├── config.py               # Configurable discount steps, safety cutoff, elasticity factor, statuses
├── expiry_validator.py     # Expiry parsing, remaining time calculation, and food safety gate
├── demand_integration.py   # External XGBoost API/model adapter & deterministic sample input (no randomness)
├── pricing_engine.py       # Surplus calculation, candidate evaluation, cost-floor enforcement, recommendation
├── api_interface.py        # Ready-to-mount FastAPI APIRouter and standalone app factory
├── test_pricing.py         # Unit test suite + runnable demo scenarios
├── requirements.txt        # Optional dependencies for FastAPI integration
└── README.md               # Setup, assumptions, integration, and execution guide
```

---

## Workflow

1. **Input Validation** — Rejects invalid product names, prices (`original_price <= 0`, `cost_price < 0`, `original_price < cost_price`), stock (negative/non-integer), demand (negative/NaN/inf), and expiry formats.
2. **Demand Resolution** — Accepts an explicit predicted demand value (sample test input or pre-fetched ML output) or calls the external XGBoost HTTP API. **Never generates random predictions.**
3. **Expected Surplus Calculation** — Computes `max(0, available_stock - predicted_demand)` so surplus is never negative.
4. **Food Safety Validation (Hard Gate)** — Checks remaining time until expiry against `safe_cutoff_hours` (default `4.0` hours).
   - `remaining_seconds <= 0` → `EXPIRED` / `DO_NOT_SELL`
   - `remaining_hours <= safe_cutoff_hours` → `UNSAFE` / `DO_NOT_SELL`
   - Food safety is **never overridden** to increase revenue.
5. **Zero-Stock Check** — If `available_stock == 0`, returns `OUT_OF_STOCK` with no price recommendation.
6. **Candidate Price Generation & Minimum Price Floor** — Evaluates discount percentages `[0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50]`. Any candidate price below `cost_price` is rejected.
7. **Candidate Price Evaluation** — Uses a transparent linear price-elasticity assumption:
   ```text
   demand_multiplier = 1 + (discount_percent / 100) * PRICE_ELASTICITY_FACTOR
   estimated_demand  = predicted_demand * demand_multiplier
   expected_sales    = min(available_stock, max(0, round(estimated_demand)))
   remaining_stock   = max(0, available_stock - expected_sales)
   expected_revenue  = expected_sales * candidate_price
   ```
   (Default `PRICE_ELASTICITY_FACTOR = 1.5`, meaning every 10% discount raises expected demand by 15%.)
8. **Candidate Selection** — Picks the highest `expected_revenue`, breaking ties by lowest `remaining_stock` (less waste), then lowest `discount_percentage` (better margin).

---

## Setup & Execution

### 1. Run Unit Tests & Demo Output (No External Packages Needed)

From the project root:

```powershell
python -m dynamic_pricing.test_pricing
```

Or run strictly with `unittest`:

```powershell
python -m unittest dynamic_pricing/test_pricing.py -v
```

### 2. Use as a Reusable Python Module

```python
from dynamic_pricing import recommend_price, format_recommendation_summary

result = recommend_price(
    product_name="Sourdough Bread Loaf",
    original_price=100.0,
    cost_price=50.0,
    available_stock=100,
    predicted_demand=50,
    expiry_datetime="2026-12-21 12:00:00",
)

print(format_recommendation_summary(result))
```

### 3. Connect to the ML Team's XGBoost API

Set the environment variable or pass `ml_api_url` directly:

```powershell
$env:XGBOOST_DEMAND_API_URL = "http://localhost:8001/predict"
```

```python
result = recommend_price(
    product_name="Pasteurized Milk 1L",
    original_price=60.0,
    cost_price=40.0,
    available_stock=80,
    expiry_datetime="2026-12-21 18:00:00",
    product_id="MILK-101",
    ml_features={"day_of_week": 6, "temperature_c": 29},
)
```

Expected XGBoost API response JSON:

```json
{
  "predicted_demand": 42.0,
  "model_version": "xgboost-v1.0"
}
```

### 4. FastAPI Integration

Install optional API dependencies:

```powershell
pip install -r dynamic_pricing/requirements.txt
```

**Mount into an existing FastAPI backend:**

```python
from fastapi import FastAPI
from dynamic_pricing.api_interface import router as pricing_router

app = FastAPI()
app.include_router(pricing_router)
```

**Or run standalone:**

```powershell
uvicorn dynamic_pricing.api_interface:app --reload --port 8002
```

Endpoint: `POST /api/v1/pricing/recommend`  
Health check: `GET /api/v1/pricing/health`

---

## Output Fields

Every call to `recommend_price()` returns:

- `product_name`
- `original_price`
- `recommended_selling_price`
- `discount_percentage`
- `available_stock`
- `predicted_demand`
- `expected_surplus_quantity`
- `remaining_expiry_time`
- `food_safety_status` (`SAFE`, `UNSAFE`, or `EXPIRED`)
- `selling_status` (`SELL`, `DO_NOT_SELL`, or `OUT_OF_STOCK`)
- `reason`

Additional transparency fields included: `cost_price`, `expected_sales`, `expected_revenue`, `expected_profit`, `remaining_stock_after_pricing`, `remaining_expiry_hours`, `safe_cutoff_hours`, `demand_source`, `evaluated_candidates`, and `rejected_candidates`.

