# Demo Guide — ZYNOVATE FreshPulse AI

## 1. Prerequisites
- Windows 10/11 with Python 3.11+ (`C:\Users\yuvas\zynovate-venv` or project `venv`) and Node.js 18+
- Dependencies installed (`pip install -r backend/requirements.txt -r requirements.txt` and `npm ci`)

## 2. Launching the Application
Run `START_DEMO.bat` (or start the 3 terminals manually):
1. **ML & Dynamic Pricing Service:** `http://127.0.0.1:8001` (Swagger: `http://127.0.0.1:8001/docs`)
2. **Shared FastAPI Backend (SQLite Demo Mode):** `http://127.0.0.1:8000` (Swagger: `http://127.0.0.1:8000/docs`)
3. **React Dashboard:** `http://127.0.0.1:5173`

## 3. Demonstration Walkthrough
1. **Sign In:** Open `http://127.0.0.1:5173` and sign in with the demonstration admin account (`admin@zynovate.ai` / `AdminDemo123!` in local SQLite demo mode).
2. **Overview:** View real-time **Measured** revenue, near-expiry count, **Predicted** surplus, and **Estimated** waste reduction.
3. **Inventory & Batches:**
   - Click **+ Add Product** to create a perishable product (e.g., *Bread*, category *Bakery*, original price `₹60`, min price `₹30`).
   - Click **+ Add Batch** to register `50` units with a future expiry timestamp.
   - Click **Verify** on the batch to complete staff food-safety verification.
4. **AI Prediction:**
   - Open **AI Prediction**, select the batch, and click **Run XGBoost Forecast**.
   - Observe the 6-hour predicted demand and expected surplus from `demand_model.pkl`.
5. **Dynamic Pricing:**
   - Open **Dynamic Pricing**, select the batch, and click **Recommend Price**.
   - Click **Approve** to apply the safety-validated markdown price to the batch.
6. **Record Sale:**
   - Return to **Inventory & Batches**, click **Sell** on the batch, and record a sale.
7. **Surplus & Donations:**
   - Open **Surplus & Donations**, click **Assess Surplus**, register & verify a synthetic NGO partner, create a donation request, and step through **Accept → Collect → Handover**.
8. **Notifications & Analytics:**
   - Check **Notifications** for recorded system alerts and **Analytics** for Measured vs. Predicted vs. Estimated metrics.
