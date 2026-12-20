"""Configurable HTTP client for the external Dynamic Pricing Optimization Engine.

Never substitutes fake optimization outputs when the engine is unavailable.
"""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class PricingServiceError(Exception):
    """Raised when the external dynamic pricing engine fails or is unconfigured."""

    def __init__(self, message: str, status_code: int = 503) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class PricingOptimizationRequest(BaseModel):
    """Input payload expected by the dynamic pricing optimization engine."""

    product_id: int
    batch_id: int
    predicted_demand: float = Field(ge=0)
    current_stock: float = Field(ge=0)
    original_price: float = Field(gt=0)
    current_price: float = Field(ge=0)
    remaining_shelf_life_hours: float
    min_approved_price: float = Field(ge=0)
    max_discount_percent: float = Field(ge=0, le=100)
    # Optional fields used by the standalone dynamic_pricing engine (/api/v1/pricing/recommend)
    product_name: Optional[str] = None
    expiry_datetime: Optional[str] = None
    safe_cutoff_hours: Optional[float] = Field(default=None, ge=0)
    current_time: Optional[str] = None


class PricingOptimizationResponse(BaseModel):
    """Validated response contract returned by the pricing optimization engine."""

    recommended_price: Decimal = Field(ge=0)
    discount_percentage: Decimal = Field(ge=0, le=100)
    expected_sales: Decimal = Field(ge=0)
    expected_revenue: Decimal = Field(ge=0)
    expected_remaining_stock: Decimal = Field(ge=0)
    optimization_timestamp: datetime
    rationale: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class PricingClient:
    """Thin, validated HTTP integration client for dynamic pricing optimization."""

    def __init__(
        self,
        base_url: str | None = None,
        optimize_path: str | None = None,
        api_key: str | None = None,
        timeout_seconds: float | None = None,
        enabled: bool | None = None,
    ) -> None:
        self.base_url = (
            base_url if base_url is not None else settings.PRICING_SERVICE_BASE_URL
        ).rstrip("/")
        self.optimize_path = (
            optimize_path if optimize_path is not None else settings.PRICING_SERVICE_OPTIMIZE_PATH
        )
        self.api_key = api_key if api_key is not None else settings.PRICING_SERVICE_API_KEY
        self.timeout_seconds = timeout_seconds or settings.PRICING_SERVICE_TIMEOUT_SECONDS
        self.enabled = settings.PRICING_SERVICE_ENABLED if enabled is None else enabled

    def _build_url(self) -> str:
        path = (
            self.optimize_path
            if self.optimize_path.startswith("/")
            else f"/{self.optimize_path}"
        )
        return f"{self.base_url}{path}"

    def _headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _is_dynamic_pricing_recommend_endpoint(self) -> bool:
        return self.optimize_path.rstrip("/").endswith("/pricing/recommend")

    def _build_request_body(self, payload: PricingOptimizationRequest) -> Dict[str, Any]:
        if not self._is_dynamic_pricing_recommend_endpoint():
            return payload.model_dump(mode="json")

        # Adapt to Member 4's dynamic_pricing API schema (POST /api/v1/pricing/recommend)
        from dynamic_pricing.config import CANDIDATE_DISCOUNT_PERCENTAGES

        allowed_discounts: List[float] = [
            float(d) for d in CANDIDATE_DISCOUNT_PERCENTAGES if float(d) <= payload.max_discount_percent
        ]
        if not allowed_discounts:
            allowed_discounts = [0.0]

        now_utc = datetime.now(timezone.utc)
        expiry_str = payload.expiry_datetime or (
            now_utc.strftime("%Y-%m-%d %H:%M:%S")
        )
        return {
            "product_name": payload.product_name or f"Product {payload.product_id}",
            "original_price": payload.original_price,
            "cost_price": min(payload.min_approved_price, payload.original_price),
            "available_stock": max(0, int(payload.current_stock)),
            "expiry_datetime": expiry_str,
            "predicted_demand": payload.predicted_demand,
            "current_time": payload.current_time or now_utc.strftime("%Y-%m-%d %H:%M:%S"),
            "safe_cutoff_hours": (
                payload.safe_cutoff_hours if payload.safe_cutoff_hours is not None else 4.0
            ),
            "discount_percentages": allowed_discounts,
            "product_id": str(payload.product_id),
        }

    def _parse_response_body(self, raw_data: Dict[str, Any]) -> PricingOptimizationResponse:
        if not self._is_dynamic_pricing_recommend_endpoint():
            return PricingOptimizationResponse.model_validate(raw_data)

        selling_status = raw_data.get("selling_status")
        safety_status = raw_data.get("food_safety_status")
        rec_price = raw_data.get("recommended_selling_price")

        if selling_status is None or safety_status is None:
            raise PricingServiceError(
                "Pricing optimization service response did not match expected contract.",
                status_code=502,
            )

        if selling_status != "SELL" or safety_status != "SAFE" or rec_price is None:
            reason = raw_data.get("reason") or (
                f"Pricing engine blocked recommendation (safety={safety_status}, selling={selling_status})."
            )
            raise PricingServiceError(str(reason), status_code=409)

        adapted = {
            "recommended_price": rec_price,
            "discount_percentage": raw_data["discount_percentage"],
            "expected_sales": raw_data["expected_sales"],
            "expected_revenue": raw_data["expected_revenue"],
            "expected_remaining_stock": raw_data["remaining_stock_after_pricing"],
            "optimization_timestamp": raw_data.get("optimization_timestamp")
            or datetime.now(timezone.utc).isoformat(),
            "rationale": raw_data.get("reason"),
            "metadata": {
                "food_safety_status": safety_status,
                "selling_status": selling_status,
                "expected_profit": raw_data.get("expected_profit"),
                "expected_surplus_quantity": raw_data.get("expected_surplus_quantity"),
                "demand_source": raw_data.get("demand_source"),
                "remaining_expiry_time": raw_data.get("remaining_expiry_time"),
                "remaining_safe_selling_time": raw_data.get("remaining_safe_selling_time"),
            },
        }
        return PricingOptimizationResponse.model_validate(adapted)

    async def optimize(
        self, payload: PricingOptimizationRequest
    ) -> tuple[PricingOptimizationResponse, Dict[str, Any]]:
        """Call external pricing optimization engine and strictly validate response."""
        if not self.enabled or not self.base_url:
            raise PricingServiceError(
                "Dynamic pricing optimization service is not configured. Set PRICING_SERVICE_BASE_URL in environment.",
                status_code=503,
            )

        url = self._build_url()
        body = self._build_request_body(payload)

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(url, json=body, headers=self._headers())
        except httpx.TimeoutException as exc:
            logger.error("Pricing service timeout calling %s: %s", url, exc)
            raise PricingServiceError("Pricing optimization service timed out.", status_code=504) from exc
        except httpx.RequestError as exc:
            logger.error("Pricing service connection failure calling %s: %s", url, exc)
            raise PricingServiceError(
                "Pricing optimization service is currently unreachable.", status_code=503
            ) from exc

        if response.status_code >= 500:
            logger.error("Pricing service returned server error %s", response.status_code)
            raise PricingServiceError(
                f"Pricing optimization service returned HTTP {response.status_code}.",
                status_code=503,
            )
        if response.status_code >= 400:
            logger.warning("Pricing service rejected request with HTTP %s", response.status_code)
            raise PricingServiceError(
                f"Pricing optimization service rejected request (HTTP {response.status_code}).",
                status_code=502,
            )

        try:
            raw_data = response.json()
        except ValueError as exc:
            raise PricingServiceError(
                "Pricing optimization service returned invalid JSON.", status_code=502
            ) from exc

        try:
            parsed = self._parse_response_body(raw_data)
        except PricingServiceError:
            raise
        except KeyError as exc:
            logger.error("Pricing service response missing required field: %s", exc)
            raise PricingServiceError(
                "Pricing optimization service response did not match expected contract.",
                status_code=502,
            ) from exc
        except ValidationError as exc:
            logger.error("Pricing service response failed schema validation: %s", exc.errors())
            raise PricingServiceError(
                "Pricing optimization service response did not match expected contract.",
                status_code=502,
            ) from exc

        return parsed, raw_data
