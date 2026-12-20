# Requirements & Environment — FreshPulse AI

## Software Stack
- **Python:** 3.11+
- **Backend Framework:** FastAPI, Uvicorn, SQLAlchemy 2.0, Alembic, Pydantic v2, PyJWT, bcrypt, APScheduler, httpx, websockets
- **Database:** PostgreSQL 15+ (production) / SQLite (local demonstration mode only)
- **ML & Data:** XGBoost 3.2.0, Scikit-learn, Pandas, NumPy, Joblib
- **Frontend:** React 19, Vite 8, Node.js 18+

## Dependency Files
- Root ML & Service dependencies: `requirements.txt`
- Backend API dependencies: `backend/requirements.txt`
- Dynamic Pricing dependencies: `dynamic_pricing/requirements.txt`
- Frontend dependencies: `package.json` and `package-lock.json`
- Environment templates (no secrets): `.env.example` and `backend/.env.example`
