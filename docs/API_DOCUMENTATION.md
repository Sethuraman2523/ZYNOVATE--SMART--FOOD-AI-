# API Documentation — FreshPulse AI

Interactive Swagger UIs:
- **Shared Backend:** `http://127.0.0.1:8000/docs` (OpenAPI: `/openapi.json`)
- **ML & Pricing Microservice:** `http://127.0.0.1:8001/docs`

## Shared Backend Endpoints (`/api/v1`)

| Domain | Method & Path | Description |
|---|---|---|
| Health | `GET /health` | Service and database connectivity status |
| Auth | `POST /api/v1/auth/login`, `/register`, `/logout`, `GET /me` | JWT authentication and token revocation |
| Categories | `GET /api/v1/categories`, `POST /api/v1/categories` | Product category management |
| Products | `GET /api/v1/products`, `POST /api/v1/products`, `PATCH /{id}` | Product catalog & price guardrails |
| Inventory | `GET /api/v1/inventory`, `POST /api/v1/inventory/adjust` | Stock summary and non-negative adjustments |
| Batches | `GET /api/v1/batches`, `POST /api/v1/batches`, `POST /{id}/verify`, `POST /{id}/mark-unsafe` | Batch tracking & food safety verification |
| Sales | `POST /api/v1/sales`, `GET /api/v1/sales` | Transactional sales (blocks unsafe/expired/reserved stock) |
| Predictions | `POST /api/v1/predictions`, `GET /api/v1/predictions` | Calls `service_bridge.py` (`POST /predict`) & stores forecast |
| Dynamic Pricing | `POST /api/v1/pricing/recommend`, `POST /{id}/approve`, `POST /{id}/reject`, `GET /history` | Calls `service_bridge.py` (`/api/v1/pricing/recommend`) |
| Surplus & Partners | `POST /api/v1/surplus/assess`, `POST /api/v1/partners`, `POST /{id}/verify` | Surplus assessment & NGO partner verification |
| Donations | `POST /api/v1/donations`, `POST /{id}/accept`, `/collect`, `/handover`, `/cancel` | Full donation lifecycle with stock reservation |
| Notifications | `GET /api/v1/notifications`, `POST /{id}/read` | In-app notifications & opt-in Telegram alerts |
| Analytics | `GET /api/v1/analytics/overview`, `GET /api/v1/analytics/summary` | Measured, Predicted, and Estimated metrics |

## ML & Pricing Microservice (`http://127.0.0.1:8001`)
- `GET /health` — Model & pricing engine readiness
- `GET /model-info` — XGBoost metrics, features, and dataset metadata
- `POST /predict-demand` — Direct XGBoost prediction endpoint (`api.py` contract)
- `POST /predict` — Backend adapter endpoint (`MLClient` contract)
- `POST /api/v1/pricing/recommend` — Dynamic pricing & food safety endpoint (`dynamic_pricing`)
