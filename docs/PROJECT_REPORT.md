# Project Report — FreshPulse AI (Team ZYNOVATE)

## 1. Project Overview
**FreshPulse AI** is a software-based Real-Time Dynamic Food Pricing and Surplus Clearance Engine designed for retail stores, supermarkets, bakeries, and canteens. It combines demand forecasting, constrained dynamic pricing, food-safety guardrails, and verified NGO donation workflows.

## 2. Problem Statement
Perishable food stock loses sellability rapidly as its safe selling window closes. Store teams often rely on manual expiry checks and late flat discounts, resulting in lost margin and avoidable food waste.

## 3. Proposed Solution & Methodology
- **ML Demand Forecasting:** An `XGBoost Regressor` (`demand_model.pkl`, `xgboost 3.2.0`) trained on 3,000 synthetic retail records (`2,400` train / `600` test; `MAE = 1.7255`, `RMSE = 2.3872`, `R² = 0.9184`) forecasts 6-hour demand from stock, price, hour, day of week, 1h/24h sales, shelf life, and category.
- **Dynamic Pricing Engine:** Evaluates candidate markdowns (`dynamic_pricing/pricing_engine.py`) using predicted demand and a transparent configured elasticity factor (`PRICE_ELASTICITY_FACTOR`) to recommend a revenue-optimal price while enforcing:
  - Cost price & minimum approved selling price floor
  - Maximum allowed discount %
  - Expiry timestamp & product-specific safe selling cutoff
  - Recall, unsafe, and unverified batch blocks
- **Donation & Surplus Clearance:** Staff verify eligible surplus batches, match verified NGO partners, reserve donation quantities (preventing double-allocation or selling reserved stock), and track `REQUESTED -> ACCEPTED -> COLLECTED -> HANDED_OVER`.

## 4. Productivity & Sustainability Impact (Disclosed)
- **Measured:** Actual sales revenue, markdown sales revenue, donated units handed over, discarded expired units.
- **Predicted:** XGBoost 6-hour demand and expected surplus.
- **Estimated:** Potential revenue recovery and waste reduction percentage derived from measured outcomes. No fabricated CO₂e or weight conversions are claimed where unit weights are not recorded.

## 5. Known Limitations & Future Enhancements
- **Synthetic Training Data:** `demand_model.pkl` is trained on synthetic data (`generate_dataset.py`); production deployment requires retraining on store POS history.
- **Assumed Price Elasticity:** Real-world price elasticity varies by SKU and neighborhood; future versions can learn per-SKU elasticity from historical markdowns.
- **PostgreSQL in Local Demo:** Local demo mode uses SQLite (`backend/local_demo.py`) when PostgreSQL is unavailable; production requires PostgreSQL with Alembic migrations (`alembic upgrade head`).
- **Physical Safety:** Software enforces timestamps and staff verification flags, but cannot physically inspect food quality.
