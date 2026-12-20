"""Configurable HTTP client for the external ML demand forecasting service (XGBoost/LightGBM).

Never fabricates predictions when the ML service is unconfigured or unavailable.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class MLServiceError(Exception):
    """Raised when the external ML service cannot satisfy a prediction request."""

    def __init__(self, message: str, status_code: int = 503) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class MLHistoricalSalePoint(BaseModel):
    date: str
    quantity_sold: float
    avg_price: float


class MLDiscountHistoryPoint(BaseModel):
    timestamp: str
    previous_price: float
    new_price: float
    discount_percentage: float


class MLPredictionRequest(BaseModel):
    """Standard request contract sent to the ML demand prediction microservice."""

    product_id: int
    batch_id: int
    current_quantity: float = Field(ge=0)
    original_price: float = Field(gt=0)
    current_price: float = Field(ge=0)
    historical_sales: List[MLHistoricalSalePoint] = Field(default_factory=list)
    hour_of_day: int = Field(ge=0, le=23)
    day_of_week: int = Field(ge=0, le=6)
    remaining_shelf_life_hours: float
    prediction_horizon_hours: int = Field(default=6, gt=0)
    discount_history: List[MLDiscountHistoryPoint] = Field(default_factory=list)
    product_category: Optional[str] = None


class MLPredictionResponse(BaseModel):
    """Validated response contract expected from the ML model service."""

    predicted_demand: Decimal = Field(ge=0)
    expected_surplus_quantity: Decimal = Field(ge=0)
    prediction_horizon_hours: int = Field(gt=0)
    model_version: str = Field(min_length=1)
    prediction_timestamp: datetime
    metadata: Optional[Dict[str, Any]] = None


class MLClient:
    """Thin, validated HTTP integration client for demand forecasting."""

    def __init__(
        self,
        base_url: str | None = None,
        predict_path: str | None = None,
        api_key: str | None = None,
        timeout_seconds: float | None = None,
        enabled: bool | None = None,
    ) -> None:
        self.base_url = (base_url if base_url is not None else settings.ML_SERVICE_BASE_URL).rstrip("/")
        self.predict_path = predict_path if predict_path is not None else settings.ML_SERVICE_PREDICT_PATH
        self.api_key = api_key if api_key is not None else settings.ML_SERVICE_API_KEY
        self.timeout_seconds = timeout_seconds or settings.ML_SERVICE_TIMEOUT_SECONDS
        self.enabled = settings.ML_SERVICE_ENABLED if enabled is None else enabled

    def _build_url(self) -> str:
        path = self.predict_path if self.predict_path.startswith("/") else f"/{self.predict_path}"
        return f"{self.base_url}{path}"

    def _headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def predict(self, payload: MLPredictionRequest) -> tuple[MLPredictionResponse, Dict[str, Any]]:
        """Send feature payload to external ML service and validate response strictly."""
        if not self.enabled or not self.base_url:
            raise MLServiceError(
                "ML demand prediction service is not configured. Set ML_SERVICE_BASE_URL in environment.",
                status_code=503,
            )

        url = self._build_url()
        body = payload.model_dump(mode="json")

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(url, json=body, headers=self._headers())
        except httpx.TimeoutException as exc:
            logger.error("ML service timeout calling %s: %s", url, exc)
            raise MLServiceError("ML prediction service timed out.", status_code=504) from exc
        except httpx.RequestError as exc:
            logger.error("ML service connection failure calling %s: %s", url, exc)
            raise MLServiceError("ML prediction service is currently unreachable.", status_code=503) from exc

        if response.status_code >= 500:
            logger.error("ML service returned server error %s", response.status_code)
            raise MLServiceError(
                f"ML prediction service returned HTTP {response.status_code}.",
                status_code=503,
            )
        if response.status_code >= 400:
            logger.warning("ML service rejected request with HTTP %s", response.status_code)
            raise MLServiceError(
                f"ML prediction service rejected request (HTTP {response.status_code}).",
                status_code=502,
            )

        try:
            raw_data = response.json()
        except ValueError as exc:
            raise MLServiceError("ML prediction service returned invalid JSON.", status_code=502) from exc

        try:
            parsed = MLPredictionResponse.model_validate(raw_data)
        except ValidationError as exc:
            logger.error("ML service response failed schema validation: %s", exc.errors())
            raise MLServiceError(
                "ML prediction service response did not match expected contract.",
                status_code=502,
            ) from exc

        return parsed, raw_data
