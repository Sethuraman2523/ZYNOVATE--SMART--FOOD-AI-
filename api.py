"""FastAPI prediction service for FreshPulse AI.

Exposes the trained XGBoost demand forecasting and surplus calculation engine
via a clean REST contract independent of Streamlit.
"""

from __future__ import annotations

from typing import Union

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

try:
    from .predict_demand import (
        ModelNotReadyError,
        is_model_available,
        load_model_artifacts,
        predict_demand,
    )
except ImportError:
    from predict_demand import (
        ModelNotReadyError,
        is_model_available,
        load_model_artifacts,
        predict_demand,
    )

app = FastAPI(
    title="FreshPulse AI – Demand Prediction API",
    description="Real-time product demand forecasting and expected surplus calculation API powered by XGBoost.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class PredictionRequest(BaseModel):
    product_id: str = Field(..., min_length=1, examples=["PROD-101"])
    product_category: str = Field(..., min_length=1, examples=["Bakery"])
    stock_quantity: float = Field(..., ge=0, examples=[45])
    selling_price: float = Field(..., gt=0, examples=[4.20])
    hour: int = Field(..., ge=0, le=23, examples=[18])
    day_of_week: Union[int, str] = Field(
        ...,
        description="Integer 0 (Monday) through 6 (Sunday), or day name string (e.g., 'Friday').",
        examples=["Friday"],
    )
    sales_last_1h: float = Field(..., ge=0, examples=[5])
    sales_last_24h: float = Field(..., ge=0, examples=[72])
    hours_to_expiry: float = Field(..., ge=0, examples=[10.0])


class PredictionResponse(BaseModel):
    product_id: str
    predicted_demand: float
    surplus_quantity: float
    stock_quantity: Union[int, float]
    prediction_horizon: str


@app.get("/")
def root() -> dict:
    return {
        "service": "FreshPulse AI Demand Prediction API",
        "version": "1.0.0",
        "model_ready": is_model_available(),
        "endpoint": "POST /predict-demand",
    }


@app.get("/health")
def health() -> dict:
    ready = is_model_available()
    return {
        "status": "healthy" if ready else "model_not_ready",
        "model_ready": ready,
    }


@app.get("/model-info")
def model_info() -> dict:
    try:
        _, config = load_model_artifacts()
    except ModelNotReadyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return {
        "algorithm": config.get("algorithm"),
        "prediction_horizon": config.get("prediction_horizon"),
        "dataset_size": config.get("dataset_size"),
        "train_records": config.get("train_records"),
        "test_records": config.get("test_records"),
        "metrics": config.get("metrics"),
        "feature_columns": config.get("feature_columns"),
        "engineered_features": config.get("engineered_features"),
        "trained_at": config.get("trained_at"),
    }


@app.post("/predict-demand", response_model=PredictionResponse)
def predict_demand_endpoint(payload: PredictionRequest) -> PredictionResponse:
    """Predict 6-hour customer demand and expected surplus for a single product."""
    try:
        result = predict_demand(payload.model_dump())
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

    return PredictionResponse(
        product_id=result["product_id"],
        predicted_demand=result["predicted_demand"],
        surplus_quantity=result["surplus_quantity"],
        stock_quantity=result["stock_quantity"],
        prediction_horizon=result["prediction_horizon"],
    )
