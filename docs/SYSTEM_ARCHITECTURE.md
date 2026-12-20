# System Architecture — FreshPulse AI

```mermaid
flowchart LR
    UI["React Dashboard (5173)\nApp.jsx + api.js"] -->|REST + JWT /api/v1| BE["FastAPI Shared Backend (8000)\nbackend/app/main.py"]
    BE -->|SQLAlchemy ORM| DB[("PostgreSQL (Prod)\nSQLite Demo (Local)")]
    BE -->|POST /predict| BRIDGE["ML & Pricing Bridge (8001)\nservice_bridge.py"]
    BE -->|POST /api/v1/pricing/recommend| BRIDGE
    BRIDGE --> ML["XGBoost Model\npredict_demand.py + demand_model.pkl"]
    BRIDGE --> DP["Dynamic Pricing & Safety\ndynamic_pricing/pricing_engine.py"]
    BE -.->|Opt-in Only / Disabled in Test| TG["Telegram Bot API"]
```

## Service Ports
- **5173:** React + Vite Frontend (`App.jsx`, `api.js`, `styles.css`)
- **8000:** Shared FastAPI Backend (`backend/app/main.py` or `backend/local_demo.py`)
- **8001:** Unified ML Demand Prediction & Dynamic Pricing Microservice (`service_bridge.py`)
