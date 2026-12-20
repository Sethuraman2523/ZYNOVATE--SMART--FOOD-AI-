# FreshPulse AI — Real-Time Dynamic Food Pricing & Surplus Clearance Engine

**Forecast demand, price responsibly, rescue edible surplus, and measure real impact before perishable stock expires.**

---

## 1. Project Information

| Attribute | Details |
|---|---|
| **Project Name** | FreshPulse AI |
| **Team Name** | ZYNOVATE |
| **Problem Statement** | Real-Time Dynamic Food Pricing & Surplus Clearance Engine for Retail Stores, Supermarkets, Bakeries and Canteens |
| **Domain** | AI and ML for Productivity and Sustainability |
| **Institution** | Vel Tech High Tech Dr. Rangarajan Dr. Sakunthala Engineering College, Chennai |
| **Department** | Artificial Intelligence and Data Science (AI & DS) |
| **Faculty Mentor** | Ms. Pavithra M |
| **GitHub Repository** | https://github.com/Sethuraman2523/ZYNOVATE--SMART--FOOD-AI- |

---

## 2. Meet Team Zynovate & Individual Contributions

All five team members belong to the **Department of Artificial Intelligence and Data Science (AI & DS)** and contributed distinct modules preserved in this repository's commit history:

| Member | Role | Technical Contributions |
|---|---|---|
| **Sethuraman B** | Backend & Integration Lead | FastAPI backend development (`backend/app/`); PostgreSQL database configuration; SQLAlchemy database models; Alembic migrations (`backend/alembic/`); JWT authentication & token revocation; Role-Based Access Control (`ADMIN`, `STORE_MANAGER`, `STAFF`, `DONATION_PARTNER`); product, category, inventory, batch, and sales APIs; backend service architecture; audit logging; backend testing (32 tests passing on SQLite + PostgreSQL concurrency test) and CI configuration. |
| **Shyamala G** | AI/ML Lead | Synthetic sales dataset generation (`generate_dataset.py`); data preprocessing and cleaning (`preprocessing.py`); shared feature engineering (`feature_engineering.py`); XGBoost Regressor model development, training, and evaluation (`train_model.py`); 6-hour demand forecasting and expected surplus calculation (`predict_demand.py`); saved model artifact (`demand_model.pkl`) and feature configuration (`model_config.json`); standalone ML prediction API (`api.py`). |
| **Vishva J** | Frontend Lead | React dashboard development (`App.jsx`, `main.jsx`); responsive green sustainability-themed interface (`styles.css`); Login page; Inventory & Batches management interface; Product and Batch creation modals; AI Prediction dashboard; Dynamic Pricing interface; Surplus & Donation management interface; Notifications and Analytics views; original frontend API client (`api.js`). |
| **Shamitha M** | Dynamic Pricing & Algorithm Lead | Dynamic pricing optimization algorithm (`dynamic_pricing/pricing_engine.py`); demand prediction integration (`dynamic_pricing/demand_integration.py`); candidate discount evaluation; transparent price elasticity assumption (`PRICE_ELASTICITY_FACTOR`); revenue optimization; cost floor and minimum selling price restrictions; expiry and safe selling cutoff validation (`dynamic_pricing/expiry_validator.py`); unsafe product restrictions; dynamic pricing FastAPI router (`dynamic_pricing/api_interface.py`); 23 automated pricing and safety tests (`dynamic_pricing/test_pricing.py`). |
| **Yuvashri N** | Donation, Notifications, Testing & Final Integration Lead | Surplus inventory identification (`backend/services/surplus_engine.py`); donation eligibility validation (`donation_eligibility.py`); donation partner matching (`donation_partner.py`); donation request and tracking workflow (`donation_service.py`, `clearance_workflow.py`, `backend/routers/donations.py`); customer and NGO notification helpers (`notification_service.py`); Telegram Bot API integration (`telegram_service.py`); ML-powered donation prediction and preview API (`ml_integration.py`); donation acceptance, collection, and handover tracking; 30 automated donation, ML, and integration tests (`tests/`); integration of all five members' modules; final shared API bridge (`service_bridge.py`) and frontend/backend integration; live API verification; GitHub branch management and final pull request; final project documentation and submission packaging. |

---

## 3. Problem Statement

Retail stores, supermarkets, bakeries, and canteens manage perishable items with short shelf lives and fluctuating hourly demand. When staff track batch expiry manually, markdowns often happen too late to clear stock, while edible surplus is discarded instead of being routed to verified food recovery partners in time for safe consumption.

---

## 4. Motivation and Ideology

FreshPulse AI is built around a continuous four-stage operational decision cycle:

```text
PREDICT  →  PRICE  →  RESCUE  →  MEASURE
```

- **PREDICT:** Forecast 6-hour product demand using the trained XGBoost model before a batch reaches the end of its safe selling period.
- **PRICE:** Evaluate candidate discounts using anticipated demand, remaining inventory, original price, cost floor, and food-safety cutoffs, then recommend a responsible price for manager approval.
- **RESCUE:** When safe, eligible surplus remains, coordinate donation with a verified partner and track acceptance, collection, and final handover while preventing reserved stock from being sold.
- **MEASURE:** Record actual sales transactions, markdown revenue, donated quantities, discarded inventory, ML predictions, and separately labeled impact estimates.

This system is not merely a stock tracker or a discount generator: it unifies AI-driven demand forecasting, constrained pricing, food safety enforcement, donation coordination, and transparent analytics in one platform. **Human verification remains essential** — software enforces timestamps, flags, and workflow gates, but cannot establish physical food safety alone.

---

## 5. Proposed Solution

FreshPulse AI connects a React operational dashboard (`5173`) to a FastAPI shared backend (`8000`) and a dedicated ML & Dynamic Pricing microservice (`8001`):

1. Store staff register products, perishable batches, expiry timestamps, and safe selling cutoffs, and perform explicit staff safety verification.
2. The backend aggregates recent batch sales and calls the ML bridge (`POST /predict`) to run the trained XGBoost Regressor (`demand_model.pkl`) for 6-hour demand and expected surplus.
3. The Dynamic Pricing Engine evaluates candidate markdowns (`0%–50%`) subject to cost/minimum price floors, maximum discount limits, and safe cutoff windows, queuing recommendations for manager approval.
4. Eligible, safety-verified surplus that remains is assessed for donation, matched with verified NGO partners, and tracked through `REQUESTED → ACCEPTED → COLLECTED → HANDED_OVER`.

---

## 6. Key Features

- **JWT Authentication & RBAC:** Role-based permissions for `ADMIN`, `STORE_MANAGER`, `STAFF`, and `DONATION_PARTNER` with token revocation on logout and rate-limited auth routes.
- **Batch & Food Safety Enforcement:** Tracks `expires_at`, `safe_selling_cutoff_at`, `is_safety_verified`, `is_unsafe`, and `is_recalled`; automatically blocks unsafe, expired, or unverified batches from sale, markdown, or donation.
- **Live XGBoost Demand Forecasting:** Uses actual trained `XGBoost Regressor` artifacts (`demand_model.pkl`, `model_config.json`) with shared train/serve feature engineering.
- **Constrained Dynamic Pricing:** Optimizes expected revenue across candidate discounts while enforcing minimum selling prices, cost floors, and expiry cutoffs, requiring manager approval before updating batch prices.
- **Donation Stock Reservation & Lifecycle:** Prevents selling stock reserved for active donations and enforces strict state transitions (`REQUESTED → ACCEPTED → COLLECTED → HANDED_OVER`).
- **Audit Logs, Notifications & WebSockets:** Records every critical action in `audit_logs`, logs in-app notifications (with opt-in Telegram support), and broadcasts real-time updates over `/ws`.
- **Transparent Analytics:** Separates **Measured**, **Predicted**, and **Estimated** values without fabricating environmental or recovery percentages.

---

## 7. Complete System Architecture

```mermaid
flowchart TD
    Users["Store Manager / Staff / Donation Partner"] --> UI["React Dashboard (Port 5173)\nApp.jsx + api.js + styles.css"]
    UI -->|REST + JWT /api/v1 & /ws| BE["Shared FastAPI Backend (Port 8000)\nbackend/app/main.py"]
    BE --> Auth["Authentication & RBAC\nJWT + Token Revocation + Rate Limit"]
    Auth --> Core["Inventory / Batch / Sales Services\nSafetyService + Audit Logs"]
    Core --> ORM["SQLAlchemy ORM Layer\nbackend/app/models/"]
    ORM --> DB[("PostgreSQL Configuration\nSQLite Local Demonstration")]

    BE <-->|"POST /predict & /api/v1/pricing/recommend"| Bridge["ML & Pricing Microservice (Port 8001)\nservice_bridge.py"]
    Bridge --> ML["Trained XGBoost Demand Model\npredict_demand.py + demand_model.pkl"]
    Bridge --> DP["Dynamic Pricing Engine\ndynamic_pricing/pricing_engine.py"]
    DP --> Guard["Safety & Pricing Guardrails\nCost Floor + Max Discount + Cutoff"]
    Guard --> Approval["Manager Approval\nPOST /api/v1/pricing/{id}/approve"]

    Core --> Donation["Surplus & Donation Services\nPartner Management + Stock Reservation"]
    Core --> Sched["Expiry & Cutoff Scheduler\nAPScheduler"]
    Core --> Notif["Notification Logs & Optional Telegram\nnotification_service + telegram_client"]
    Core --> Analytics["Analytics Dashboard\nMeasured / Predicted / Estimated"]
```

---

## 8. Layer-by-Layer Architectural Explanation

| Layer | Location | Responsibility |
|---|---|---|
| **Presentation Layer** | `App.jsx`, `api.js`, `styles.css`, `index.html` | Vite + React 19 single-page dashboard providing Login, Overview, Inventory & Batches, AI Prediction, Dynamic Pricing, Surplus & Donations, Notifications, and Analytics. |
| **API & Security Layer** | `backend/app/routes/`, `backend/app/core/` | Versioned `/api/v1` FastAPI routers, JWT signing/verification (`PyJWT`), `bcrypt` password hashing, RBAC dependencies, CORS, and auth rate limiting. |
| **Business Service Layer** | `backend/app/services/`, `backend/services/` | Transactional sales, batch safety validation (`SafetyService`), prediction orchestration, pricing approval workflow, surplus assessment, donation lifecycle, and audit logging. |
| **Data Access Layer** | `backend/app/models/`, `backend/alembic/` | 14 SQLAlchemy ORM models with check constraints, foreign keys, and Alembic schema migrations for PostgreSQL (with SQLite demo launcher in `backend/local_demo.py`). |
| **ML & Pricing Microservice** | `service_bridge.py`, `predict_demand.py`, `dynamic_pricing/` | Unified FastAPI service on port `8001` bridging backend requests to Shyamala's XGBoost model and Shamitha's Dynamic Pricing & Food Safety Engine. |

---

## 9. End-to-End Application Workflow

```mermaid
flowchart LR
    A["Product Registration"] --> B["Batch Registration"]
    B --> C["Expiry & Safety Validation"]
    C -->|Expired / Unsafe / Recalled| X1["Blocked from Sale, Markdown & Donation"]
    C -->|Safe & Verified| D["XGBoost Demand Forecast (6h)"]
    D --> E["Expected Surplus Calculation"]
    E --> F["Candidate Price Evaluation"]
    F -->|Below Cost / Cutoff Violated| X2["Markdown Blocked"]
    F -->|Feasible| G["Price Recommendation"]
    G --> H["Manager Approval"]
    H --> I["Actual Sales Recording"]
    I --> J["Remaining Stock Assessment"]
    J --> K{"Eligible Surplus?"}
    K -->|Unverified / Unsafe / No Surplus| X3["Donation Blocked or Held"]
    K -->|Verified & Safe| L["Verified NGO Partner"]
    L --> M["Donation Request"]
    M --> N["Partner Acceptance"]
    N --> O["Collection"]
    O --> P["Final Handover"]
    P --> Q["Inventory & Analytics Update"]
```

---

## 10. AI/ML Methodology

The demand forecasting pipeline (`generate_dataset.py` → `preprocessing.py` → `feature_engineering.py` → `train_model.py` → `predict_demand.py`) prevents train-serve skew by sharing `feature_engineering.py` between training and live inference:

1. **Dataset Generation (`generate_dataset.py`):** Generates synthetic retail sales records across 6 food categories (`Bakery`, `Beverages`, `Dairy`, `Meat & Seafood`, `Prepared Meals`, `Produce`).
2. **Preprocessing (`preprocessing.py`):** Validates numeric ranges, normalizes day-of-week values, and outputs `cleaned_sales_dataset.csv`.
3. **Feature Engineering (`feature_engineering.py`):** Computes 4 engineered features (`sales_velocity`, `stock_demand_ratio`, `peak_hour_indicator`, `expiry_urgency`) alongside 7 base numeric features and 6 one-hot category features (`17` total model features), saved to `featured_sales_dataset.csv`.
4. **Model Training (`train_model.py`):** Trains an `XGBRegressor` (`n_estimators=250`, `max_depth=5`, `learning_rate=0.06`, `subsample=0.85`, `colsample_bytree=0.85`) and saves `demand_model.pkl` and `model_config.json`.
5. **Surplus Calculation (`predict_demand.py`):**

```text
Expected Surplus = max(0, Available Stock - Predicted Demand)
```

> **Important:** Expected surplus is a planning estimate, not automatic permission to donate food or proof of actual waste reduction.

---

## 11. Dataset Description

- **Source:** Synthetic retail dataset (`sales_dataset.csv`) generated by `generate_dataset.py`.
- **Total Records:** `3,000` (`2,400` training records / `600` testing records; `80/20` split, `random_state=42`).
- **Target Variable:** `demand_next_6h` (units demanded over the next 6 hours).
- **Categories:** `Bakery`, `Beverages`, `Dairy`, `Meat & Seafood`, `Prepared Meals`, `Produce`.
- **Limitation:** The model was evaluated on synthetic data and has not yet been validated against live retail POS history.

---

## 12. Model Evaluation Metrics

Recorded in `model_config.json` on the 600-record held-out synthetic test split:

| Metric | Value | Meaning |
|---|---|---|
| **MAE** (Mean Absolute Error) | `1.7255` | Average absolute difference between predicted and actual 6-hour unit demand is ~1.73 units. |
| **RMSE** (Root Mean Squared Error) | `2.3872` | Penalizes larger forecasting errors; ~2.39 units on the synthetic test split. |
| **R²** (Coefficient of Determination) | `0.9184` | Regression goodness-of-fit indicating the model explains 91.84% of variance in `demand_next_6h` on the synthetic test split (not a classification accuracy score). |

---

## 13. Dynamic Pricing Methodology

Implemented in `dynamic_pricing/pricing_engine.py`:

- Evaluates candidate discount percentages: `[0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50]` (filtered by the product's `max_discount_percent`).
- Uses a transparent linear price-elasticity assumption (`PRICE_ELASTICITY_FACTOR = 1.5` in `dynamic_pricing/config.py`):
  `estimated_demand = baseline_predicted_demand * (1 + (discount_percent / 100) * PRICE_ELASTICITY_FACTOR)`
- Caps expected sales at `available_stock`, computes expected revenue (`candidate_price * expected_sales`), and selects the feasible candidate price maximizing expected revenue.
- Requires explicit manager approval (`POST /api/v1/pricing/{id}/approve`) before updating `batch.current_price`.

---

## 14. Food Safety Guardrails

Enforced across `dynamic_pricing/expiry_validator.py` and `backend/app/services/safety_service.py`:

- **Expiry Block:** Batches at or past `expires_at` are strictly blocked from sale, markdown, and donation.
- **Safe Selling Cutoff:** Batches inside `safe_selling_cutoff_at` (default `4.0` hours in `dynamic_pricing`, `60` minutes configurable per product in `backend/app`) are blocked from commercial sale/markdown.
- **Recall & Unsafe Flags:** Batches marked `is_recalled` or `is_unsafe` are blocked across all clearance routes.
- **Staff Safety Verification:** Donations require explicit `is_safety_verified = True` confirmation by store staff.
- **Price Bounds:** Candidate prices cannot drop below `cost_price` or `min_selling_price`, nor exceed `original_price` or `max_discount_percent`.

---

## 15. Surplus Clearance and Donation Workflow

1. Staff or managers run surplus assessment (`POST /api/v1/surplus/assess`) or select a safety-verified batch.
2. Verified NGO partners (`is_verified = True`) are matched.
3. Creating a donation (`POST /api/v1/donations`) reserves the requested quantity against `batch.remaining_quantity` so reserved stock cannot be sold or double-allocated.
4. Status transitions are strictly enforced: `REQUESTED` (or `AVAILABLE`) → `ACCEPTED` → `COLLECTED` → `HANDED_OVER` (or `REJECTED` / `CANCELLED`).
5. On `HANDED_OVER`, `batch.remaining_quantity` and `inventory` are updated atomically and logged in `inventory_movements`.

---

## 16. Telegram and Notification Functionality

- **In-App Notifications:** Stored in the `notifications` table for expiry alerts, pricing updates, and donation events, viewable on the Notifications page (`GET /api/v1/notifications`).
- **Telegram Bot Integration:** Implemented in `backend/app/integrations/telegram_client.py` and `backend/services/telegram_service.py` using environment variables (`TELEGRAM_ENABLED`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_DEFAULT_CHAT_ID`).
- **Safety Default:** `TELEGRAM_ENABLED` defaults to `false` during development and testing; only opted-in recipients receive messages when enabled.

---

## 17. Productivity Benefits

- **Reduced Manual Expiry Monitoring:** Automated near-expiry scanning replaces manual shelf-by-shelf checks.
- **Centralized Inventory Visibility:** Unified view of batches, remaining quantities, reserved donation stock, and safety status.
- **Demand-Informed Decisions:** 6-hour XGBoost forecasts replace guesswork when estimating end-of-day surplus.
- **Responsible Price Recommendations:** Automated candidate evaluation with manager approval reduces manual pricing calculations.
- **Traceable Donation & Notification Records:** Audit logs and persisted status transitions streamline partner coordination.

---

## 18. Sustainability Benefits & Social Impact (SDG Alignment)

- **Potential Reduction of Avoidable Food Disposal:** Timely markdowns and pre-expiry donation routing target edible stock before it spoils.
- **Safe Surplus Redistribution:** Connects verified retailers with verified food recovery partners under explicit safety gates.
- **Transparent Impact Tracking:** Analytics distinguish **Measured** outcomes (actual sales revenue, markdown revenue, donated units, discarded units), **Predicted** values (expected demand/surplus), and **Estimated** values (derived recovery/waste reduction).
- **SDG Alignment:**
  - **SDG 2 — Zero Hunger:** Supports safe redistribution of edible surplus food to community partners.
  - **SDG 12 — Responsible Consumption and Production:** Targets retail food waste reduction through demand-aware pricing and inventory visibility.

---

## 19. Technology Stack

| Category | Technologies |
|---|---|
| **Frontend** | React 19, Vite 8, JavaScript (ES Modules), CSS3 |
| **Backend** | Python 3.11, FastAPI, Uvicorn, SQLAlchemy 2.0, Alembic, Pydantic v2, PyJWT, bcrypt, APScheduler, httpx, WebSockets |
| **AI / ML** | XGBoost 3.2.0, Scikit-learn, Pandas, NumPy, Joblib |
| **Database** | PostgreSQL 15+ (configured via Alembic), SQLite (local demonstration mode) |
| **Testing** | Pytest, pytest-asyncio, FastAPI TestClient, Playwright (Headless Edge) |

---

## 20. Database Architecture

Defined in `backend/app/models/` and `backend/alembic/versions/0001_initial_schema.py`:

- **Users & RBAC:** `roles`, `users`, `revoked_tokens`, `audit_logs`
- **Catalog & Stock:** `categories`, `products`, `batches`, `inventories`, `inventory_movements`
- **Transactions & Pricing:** `sales`, `sale_items`, `predictions`, `price_history`
- **Surplus, Donations & Alerts:** `surplus_records`, `donation_partners`, `donations`, `notifications`

---

## 21. API Architecture

Interactive Swagger UIs when running locally:
- **Shared Backend:** `http://127.0.0.1:8000/docs`
- **ML & Pricing Microservice:** `http://127.0.0.1:8001/docs`

Key `/api/v1` route groups on port `8000`:
- `/auth` (login, register, logout, me)
- `/categories`, `/products`, `/inventory`, `/batches` (including `/verify`, `/mark-unsafe`, `/near-expiry`)
- `/sales`
- `/predictions`
- `/pricing` (`/recommend`, `/{id}/approve`, `/{id}/reject`, `/history`)
- `/surplus`, `/partners`, `/donations` (`/{id}/accept`, `/collect`, `/handover`, `/cancel`)
- `/notifications`, `/analytics` (`/overview`, `/summary`)

---

## 22. Application Screenshots

| Login | Overview |
|---|---|
| ![Login](docs/screenshots/01_login.png) | ![Overview](docs/screenshots/02_overview.png) |

| Inventory & Batches | AI Demand Prediction |
|---|---|
| ![Inventory](docs/screenshots/03_inventory.png) | ![AI Prediction](docs/screenshots/04_prediction.png) |

| Dynamic Pricing | Surplus & Donations |
|---|---|
| ![Dynamic Pricing](docs/screenshots/05_pricing.png) | ![Surplus & Donations](docs/screenshots/06_donations.png) |

| Notifications | Analytics |
|---|---|
| ![Notifications](docs/screenshots/07_notifications.png) | ![Analytics](docs/screenshots/08_analytics.png) |

---

## 23. Repository Folder Structure

```text
ZYNOVATE--SMART--FOOD-AI-/
├── App.jsx, api.js, main.jsx, styles.css, index.html   # React frontend dashboard
├── package.json, package-lock.json                     # Frontend dependencies
├── service_bridge.py                                   # Unified ML + Pricing microservice (8001)
├── api.py, predict_demand.py, feature_engineering.py   # XGBoost ML serving & feature pipeline
├── generate_dataset.py, preprocessing.py, train_model.py
├── demand_model.pkl, model_config.json                 # Trained XGBoost model & config
├── sales_dataset.csv, cleaned_sales_dataset.csv, featured_sales_dataset.csv
├── START_DEMO.bat                                      # Windows one-click demo launcher
├── backend/
│   ├── local_demo.py                                   # Explicit SQLite local demo launcher (8000)
│   ├── alembic/                                        # PostgreSQL Alembic migrations
│   ├── app/                                            # Shared FastAPI backend (models, routes, services)
│   ├── routers/, services/                             # Donation & surplus clearance modules
│   └── tests/                                          # Shared backend pytest suite
├── dynamic_pricing/                                    # Dynamic pricing & food safety engine + tests
├── tests/                                              # Donation, ML & system integration tests
└── docs/                                               # Reports, architecture, screenshots & PPTX
```

---

## 24. Installation Prerequisites & Local Execution

### Prerequisites
- Python 3.11+
- Node.js 18+ and npm
- PostgreSQL 15+ (optional for production mode; SQLite demo mode is included for local demonstration)

### One-Click Demo Startup (Windows)
Run [START_DEMO.bat](START_DEMO.bat) to start all three services:
1. ML & Dynamic Pricing Microservice (`http://127.0.0.1:8001`)
2. Shared FastAPI Backend in SQLite Local Demo Mode (`http://127.0.0.1:8000`)
3. React Frontend (`http://127.0.0.1:5173`)

### Manual Startup
```powershell
# Terminal 1: ML & Pricing Microservice (port 8001)
uvicorn service_bridge:app --host 127.0.0.1 --port 8001

# Terminal 2: Shared Backend in SQLite Demo Mode (port 8000)
python backend/local_demo.py

# Terminal 3: React Frontend (port 5173)
npm ci
npm run dev -- --host 127.0.0.1 --port 5173
```

---

## 25. Demonstration Walkthrough

1. Open `http://127.0.0.1:5173` and sign in using a configured store account.
2. In **Inventory & Batches**, create a product (e.g., *Bread*, Bakery, `₹60` original price, `₹30` min price) and register a `50`-unit batch with a future expiry timestamp, then click **Verify**.
3. In **AI Prediction**, select the batch and click **Run XGBoost Forecast** to compute 6-hour demand and expected surplus.
4. In **Dynamic Pricing**, select the batch, click **Recommend Price**, and **Approve** the recommendation.
5. Record a sale in **Inventory & Batches**, then in **Surplus & Donations**, register/verify an NGO partner, create a donation request, and complete **Accept → Collect → Handover**.
6. Inspect **Notifications** and **Analytics** to view updated measured, predicted, and estimated records.

---

## 26. Testing and Verification Results

| Verification Suite | Result | Details |
|---|---|---|
| **Donation, ML & Integration Tests (`tests/`)** | **30 passed** | Workflow, API, ML integration, and system safety checks |
| **Dynamic Pricing & Safety Tests (`dynamic_pricing/test_pricing.py`)** | **23 passed** | Pricing bounds, elasticity, cutoff, and expiry blocking |
| **Shared Backend Tests (`backend/tests/` with `USE_SQLITE_FOR_UNIT_TESTS=1`)** | **32 passed** | Auth, RBAC, CRUD, safety, sales, ML/pricing contracts, donations, WebSockets (`test_postgresql_concurrent_stock_deduction_for_update` excluded from SQLite run) |
| **Total Automated Tests** | **85 passed** | Verified across all modules |
| **Live HTTP Integration Checks** | **20 passed** | End-to-end API, ML, pricing, donation, and negative guardrail checks |
| **React Production Build (`npm run build`)** | **Successful** | Built cleanly with Vite (`0` browser console errors in headless Edge check) |

See [docs/TEST_REPORT.md](docs/TEST_REPORT.md) for full details.

---

## 27. Documentation Links

- [Project Report](docs/PROJECT_REPORT.md)
- [System Architecture](docs/SYSTEM_ARCHITECTURE.md)
- [API Documentation](docs/API_DOCUMENTATION.md)
- [Demo Guide](docs/DEMO_GUIDE.md)
- [Test Report](docs/TEST_REPORT.md)
- [Team Contributions](docs/TEAM_CONTRIBUTIONS.md)
- [Requirements](docs/REQUIREMENTS.md)
- [Final Presentation](docs/Zynovate_VelTechHighTech_Final.pptx)

---

## 28. Known Limitations

- The current working demonstration uses SQLite (`backend/local_demo.py`).
- PostgreSQL schema and Alembic migrations exist, but full PostgreSQL concurrency validation is pending on a live PostgreSQL instance.
- ML training data (`sales_dataset.csv`) is synthetic (`generate_dataset.py`).
- Physical food safety requires trained human verification; software cannot inspect food quality.
- Telegram integration requires valid bot credentials and authorized, opted-in recipients (`TELEGRAM_ENABLED=false` by default).
- Price elasticity (`PRICE_ELASTICITY_FACTOR = 1.5`) is an explicit modeling assumption.
- Real-world sustainability outcomes require retailer POS data and baseline validation.
- Fully autonomous recurring pricing and clearance-alert automation are future work.

---

## 29. Future Scope

- Deploy against managed PostgreSQL and validate `SELECT ... FOR UPDATE` row-level concurrency under load.
- Retrain XGBoost models and learn SKU-level price elasticity from real store POS history.
- Integrate barcode/QR batch scanning and automated recurring clearance schedules.
- Add verified unit-weight conversions for food-specific CO₂e impact reporting.

---

## 30. Faculty Mentor Acknowledgment

Team **ZYNOVATE** sincerely thanks **Ms. Pavithra M**, Department of Artificial Intelligence and Data Science, **Vel Tech High Tech Dr. Rangarajan Dr. Sakunthala Engineering College, Chennai**, for her guidance, technical feedback, and continuous encouragement throughout the development of **FreshPulse AI**.
