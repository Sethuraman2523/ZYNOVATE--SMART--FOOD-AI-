# Test Report — ZYNOVATE FreshPulse AI

**Branch:** `integration/final-submission`  
**Environment:** Windows 11, Python 3.11.9 (`zynovate-venv`), Node.js v24.13.1, SQLite Local Demo Mode (`USE_SQLITE_FOR_UNIT_TESTS=1` / `backend/local_demo.py`)

> **Database Note:** PostgreSQL is not installed on the local test machine. All backend unit tests ran against isolated in-memory SQLite (`USE_SQLITE_FOR_UNIT_TESTS=1`), and the PostgreSQL-specific row-locking concurrency test (`test_postgresql_concurrent_stock_deduction_for_update`) was deselected rather than falsely reported as passing on PostgreSQL.

---

## 1. Automated Test Suites

| Suite | Command | Passed | Failed / Deselected | Notes |
|---|---|---:|---|---|
| Dynamic Pricing & Food Safety (`dynamic_pricing/test_pricing.py`) | `pytest dynamic_pricing/test_pricing.py -q` | **23** | 0 | 19 subtests passed |
| Donation, ML Integration & System Integration (`tests/`) | `pytest tests/test_donation_workflow.py tests/test_donation_api.py tests/test_ml_integration.py tests/test_ml_donation_api.py tests/test_system_integration.py -q` | **30** | 0 | Covers ML model, eligibility, partner matching, transitions |
| Shared FastAPI Backend (`backend/tests/`) | `pytest tests -k "not test_postgresql_concurrent_stock_deduction_for_update" -q` | **32** | 1 deselected (PostgreSQL-only) | Auth, RBAC, CRUD, safety, sales, ML/pricing contracts, donations, WebSockets |
| **Total Automated Unit & Integration Tests** | | **85** | **1 PostgreSQL-only deselected** | |

---

## 2. Live HTTP End-to-End Verification

Executed against live servers (`http://127.0.0.1:8000`, `http://127.0.0.1:8001`):

- **19 Positive Checks Passed:**
  - `/health` and `/docs` on both port 8000 and port 8001, plus `/model-info`
  - Admin login (`POST /api/v1/auth/login`)
  - Bakery category lookup/creation & Bread product creation (`₹60.00` original, `₹30.00` min)
  - 50-unit batch registration & staff safety verification
  - Live XGBoost 6h forecast (`predicted_demand=19.290`, `expected_surplus_quantity=30.710`, `model_version=xgboost-3.2.0`)
  - Dynamic pricing recommendation (`60.00 -> 51.00`, `15.00%` discount) & manager approval
  - 5-unit sale (`total_amount=255.00`)
  - Synthetic NGO partner registration & verification
  - 10-unit donation request -> `ACCEPT` -> `COLLECT` -> `HANDOVER`
  - Final remaining batch stock verified at `35.000` (`50 - 5 - 10`)
  - Analytics overview & notification records verified

- **8 Negative / Guardrail Checks Passed:**
  - Invalid login rejected (`401`)
  - Unverified batch donation blocked (`409`)
  - Excess donation quantity blocked (`409`)
  - Invalid donation status transition (`collect` before `accept`) blocked (`409`)
  - Selling reserved donation stock blocked (`409`)
  - Negative inventory adjustment blocked (`422`)
  - Unsafe batch sale blocked (`409`)
  - Expired batch sale blocked (`409`)

---

## 3. Frontend Production Build & Browser Verification

- **Production Build (`npm run build`):** Passed (`vite v8.4.4`, `dist/assets/index-*.js` built in 850ms).
- **Headless Edge Verification (Playwright, `1440x900`):**
  - Verified Login, Overview, Inventory & Batches, AI Prediction, Dynamic Pricing, Surplus & Donations, Notifications, and Analytics.
  - **0 console errors, 0 page errors.**
  - 8 verification screenshots captured in `docs/screenshots/`.

---

## 4. Bugs Discovered & Fixed During Integration

1. **Reserved Donation Stock Guard:** `sales_service.py` and `donation_service.py` previously checked only `batch.remaining_quantity`, allowing sales or duplicate donations against stock already reserved by active donations (`AVAILABLE`/`REQUESTED`/`ACCEPTED`/`COLLECTED`). Added aggregate reservation checks in both services.
2. **CORS Origin for `127.0.0.1:5173`:** `backend/app/core/config.py` allowed `http://localhost:5173` but not `http://127.0.0.1:5173`, causing browser `Failed to fetch` errors. Added `http://127.0.0.1:5173` and `http://127.0.0.1:3000`.
3. **Frontend API Base & Fake Login Removal:** Updated `api.js` from `/api` to `/api/v1` and removed hardcoded demo data and fake login fallback from `App.jsx`.
4. **ML & Pricing Microservice Bridge:** Created `service_bridge.py` on port `8001` to adapt `MLClient` (`/predict`) to Shyamala's XGBoost model and mount Shamitha's `dynamic_pricing` router (`/api/v1/pricing/recommend`).
5. **SQLite Demo Launcher (`backend/local_demo.py`):** Added explicit SQLite local demo mode with role/category seeding and corrected `sys.path` ordering so `app` resolves to `backend/app` rather than root `app.py`.
6. **Frontend Console Cleanliness:** Added `<link rel="icon" href="data:," />` in `index.html` and safe fallback keys in `AnalyticsPage` (`App.jsx`).
