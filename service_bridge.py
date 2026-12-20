"""Unified ML Demand Prediction & Dynamic Pricing Microservice Bridge (port 8001).

Connects:
1. Shyamala's trained XGBoost demand forecasting model (predict_demand.py / api.py)
2. Shamitha's Dynamic Pricing & Food Safety Engine (dynamic_pricing/api_interface.py)
3. Sethuraman's FastAPI shared backend contracts (MLClient & PricingClient)
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from api import PredictionRequest, PredictionResponse, model_info, predict_demand_endpoint
from dynamic_pricing.api_interface import create_router as create_pricing_router
from predict_demand import ModelNotReadyError, is_model_available, load_model_artifacts, predict_demand

CATEGORY_ALIASES: Dict[str, str] = {
    "bakery": "Bakery",
    "beverages": "Beverages",
    "dairy": "Dairy",
    "meat & seafood": "Meat & Seafood",
    "meat and seafood": "Meat & Seafood",
    "prepared meals": "Prepared Meals",
    "produce": "Produce",
    "vegetables": "Produce",
    "fruits": "Produce",
}


class BackendMLHistoricalSalePoint(BaseModel):
    date: str
    quantity_sold: float
    avg_price: float


class BackendMLDiscountHistoryPoint(BaseModel):
    timestamp: str
    previous_price: float
    new_price: float
    discount_percentage: float


class BackendMLPredictionRequest(BaseModel):
    """Matches backend/app/integrations/ml_client.py MLPredictionRequest."""

    product_id: int
    batch_id: int
    current_quantity: float = Field(ge=0)
    original_price: float = Field(gt=0)
    current_price: float = Field(ge=0)
    historical_sales: List[BackendMLHistoricalSalePoint] = Field(default_factory=list)
    hour_of_day: int = Field(ge=0, le=23)
    day_of_week: int = Field(ge=0, le=6)
    remaining_shelf_life_hours: float
    prediction_horizon_hours: int = Field(default=6, gt=0)
    discount_history: List[BackendMLDiscountHistoryPoint] = Field(default_factory=list)
    product_category: Optional[str] = None


class BackendMLPredictionResponse(BaseModel):
    """Matches backend/app/integrations/ml_client.py MLPredictionResponse."""

    predicted_demand: Decimal = Field(ge=0)
    expected_surplus_quantity: Decimal = Field(ge=0)
    prediction_horizon_hours: int = Field(gt=0)
    model_version: str = Field(min_length=1)
    prediction_timestamp: datetime
    metadata: Optional[Dict[str, Any]] = None


def _normalize_category(raw_category: Optional[str]) -> str:
    if not raw_category:
        return "Bakery"
    cleaned = raw_category.strip()
    return CATEGORY_ALIASES.get(cleaned.lower(), cleaned)


app = FastAPI(
    title="FreshPulse AI – ML & Dynamic Pricing Microservice",
    description=(
        "Unified microservice serving Shyamala's trained XGBoost demand forecasting model "
        "and Shamitha's Dynamic Pricing & Food Safety Engine."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount Shamitha's Dynamic Pricing & Food Safety router (/api/v1/pricing/recommend, /api/v1/pricing/health)
app.include_router(create_pricing_router())


@app.get("/", tags=["Health"])
def root() -> dict:
    return {
        "service": "FreshPulse AI ML & Dynamic Pricing Microservice",
        "version": "1.0.0",
        "model_ready": is_model_available(),
        "endpoints": {
            "backend_ml_bridge": "POST /predict",
            "direct_ml_predict": "POST /predict-demand",
            "model_info": "GET /model-info",
            "dynamic_pricing": "POST /api/v1/pricing/recommend",
            "docs": "GET /docs",
        },
    }


@app.get("/health", tags=["Health"])
def health() -> dict:
    ready = is_model_available()
    return {
        "status": "healthy" if ready else "model_not_ready",
        "model_ready": ready,
        "pricing_engine": "ready",
    }


@app.get("/model-info", tags=["ML Demand Prediction"])
def get_model_info() -> dict:
    return model_info()


@app.post("/predict-demand", response_model=PredictionResponse, tags=["ML Demand Prediction"])
def predict_demand_direct(payload: PredictionRequest) -> PredictionResponse:
    return predict_demand_endpoint(payload)


@app.post("/predict", response_model=BackendMLPredictionResponse, tags=["ML Backend Bridge"])
def predict_for_backend(payload: BackendMLPredictionRequest) -> BackendMLPredictionResponse:
    """Adapter endpoint called by backend/app/integrations/ml_client.py."""
    if payload.current_price <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="current_price must be greater than 0 for demand prediction.",
        )

    # Derive recent 24h and 1h sales from backend historical_sales
    if payload.historical_sales:
        latest_day_sales = max(0.0, float(payload.historical_sales[-1].quantity_sold))
        sales_last_24h = latest_day_sales
        sales_last_1h = round(latest_day_sales / 24.0, 2)
    else:
        sales_last_24h = 0.0
        sales_last_1h = 0.0

    category = _normalize_category(payload.product_category)
    ml_input = {
        "product_id": f"PROD-{payload.product_id}",
        "product_category": category,
        "stock_quantity": float(payload.current_quantity),
        "selling_price": float(payload.current_price),
        "hour": int(payload.hour_of_day),
        "day_of_week": int(payload.day_of_week),
        "sales_last_1h": sales_last_1h,
        "sales_last_24h": sales_last_24h,
        "hours_to_expiry": max(0.0, float(payload.remaining_shelf_life_hours)),
    }

    try:
        _, config = load_model_artifacts()
        result = predict_demand(ml_input)
    except ModelNotReadyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    xgb_version = config.get("xgboost_version", "unknown")
    return BackendMLPredictionResponse(
        predicted_demand=Decimal(str(result["predicted_demand"])),
        expected_surplus_quantity=Decimal(str(result["surplus_quantity"])),
        prediction_horizon_hours=payload.prediction_horizon_hours,
        model_version=f"xgboost-{xgb_version}",
        prediction_timestamp=datetime.now(timezone.utc),
        metadata={
            "algorithm": config.get("algorithm", "XGBoost Regressor"),
            "product_category_used": category,
            "prediction_horizon_label": result.get("prediction_horizon", "Next 6 hours"),
            "engineered_features": result.get("engineered_features", {}),
            "model_metrics": config.get("metrics", {}),
            "synthetic_training_data_disclosed": True,
        },
    )
