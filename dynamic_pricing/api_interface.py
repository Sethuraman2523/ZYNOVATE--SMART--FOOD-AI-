"""
FastAPI integration interface for the Zynovate Dynamic Pricing and Food Safety Engine.

This module exposes:
- `router`: an APIRouter that the backend team can mount inside an existing FastAPI app:
      from dynamic_pricing.api_interface import router as pricing_router
      app.include_router(pricing_router)
- `create_app()`: factory returning a standalone FastAPI app for local testing:
      uvicorn dynamic_pricing.api_interface:app --reload

Core pricing logic has zero dependency on FastAPI, so this file only imports
FastAPI/Pydantic when used as a web service.
"""

from typing import Any, Dict, List, Optional

from .config import DEFAULT_SAFE_CUTOFF_HOURS, PRICE_ELASTICITY_FACTOR
from .demand_integration import DemandIntegrationError
from .pricing_engine import recommend_price

try:
    from fastapi import APIRouter, FastAPI, HTTPException
    from pydantic import BaseModel, Field

    FASTAPI_AVAILABLE = True
except ImportError:  # pragma: no cover - allows core module use without FastAPI installed
    APIRouter = None
    FastAPI = None
    HTTPException = None
    BaseModel = object
    Field = lambda *args, **kwargs: None
    FASTAPI_AVAILABLE = False


def build_pricing_request_schema():
    """Return the Pydantic request schema when FastAPI/Pydantic is installed."""
    if not FASTAPI_AVAILABLE:
        raise ImportError(
            "FastAPI and Pydantic are required for api_interface. "
            "Install them with: pip install -r dynamic_pricing/requirements.txt"
        )

    class PricingRecommendationRequest(BaseModel):
        product_name: str = Field(..., min_length=1, json_schema_extra={"example": "Sourdough Bread Loaf"})
        original_price: float = Field(..., gt=0, json_schema_extra={"example": 100.0})
        cost_price: float = Field(..., ge=0, json_schema_extra={"example": 50.0})
        available_stock: int = Field(..., ge=0, json_schema_extra={"example": 100})
        expiry_datetime: str = Field(..., json_schema_extra={"example": "2026-12-21 12:00:00"})
        predicted_demand: Optional[float] = Field(None, ge=0, json_schema_extra={"example": 50.0})
        current_time: Optional[str] = Field(None, json_schema_extra={"example": "2026-12-20 12:00:00"})
        safe_cutoff_hours: float = Field(DEFAULT_SAFE_CUTOFF_HOURS, ge=0)
        discount_percentages: Optional[List[float]] = None
        elasticity_factor: float = Field(PRICE_ELASTICITY_FACTOR, ge=0)
        product_id: Optional[str] = None
        ml_api_url: Optional[str] = None
        ml_features: Optional[Dict[str, Any]] = None

    return PricingRecommendationRequest


def create_router():
    """Create a reusable FastAPI APIRouter for the Zynovate backend."""
    if not FASTAPI_AVAILABLE:
        raise ImportError(
            "FastAPI is not installed. Run: pip install -r dynamic_pricing/requirements.txt"
        )

    request_model = build_pricing_request_schema()
    pricing_router = APIRouter(prefix="/api/v1/pricing", tags=["Dynamic Pricing & Food Safety"])

    @pricing_router.get("/health")
    def health_check():
        return {"status": "ok", "service": "zynovate-dynamic-pricing-engine"}

    @pricing_router.post("/recommend")
    def get_price_recommendation(payload: request_model):
        try:
            return recommend_price(
                product_name=payload.product_name,
                original_price=payload.original_price,
                cost_price=payload.cost_price,
                available_stock=payload.available_stock,
                expiry_datetime=payload.expiry_datetime,
                predicted_demand=payload.predicted_demand,
                current_time=payload.current_time,
                safe_cutoff_hours=payload.safe_cutoff_hours,
                discount_percentages=payload.discount_percentages,
                elasticity_factor=payload.elasticity_factor,
                product_id=payload.product_id,
                ml_api_url=payload.ml_api_url,
                ml_features=payload.ml_features,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except DemandIntegrationError as exc:
            raise HTTPException(status_code=502, detail=str(exc))

    return pricing_router


def create_app():
    """Create a standalone FastAPI application wrapping the pricing router."""
    if not FASTAPI_AVAILABLE:
        raise ImportError(
            "FastAPI is not installed. Run: pip install -r dynamic_pricing/requirements.txt"
        )

    app_instance = FastAPI(
        title="Zynovate Dynamic Pricing & Food Safety Engine",
        version="1.0.0",
        description="Independent dynamic pricing and food safety validation API.",
    )
    app_instance.include_router(create_router())
    return app_instance


router = create_router() if FASTAPI_AVAILABLE else None
app = create_app() if FASTAPI_AVAILABLE else None

