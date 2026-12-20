"""Demand prediction schemas."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class PredictionRequestCreate(BaseModel):
    batch_id: int = Field(gt=0)
    prediction_horizon_hours: int = Field(default=6, gt=0, le=168)
    lookback_days: int = Field(default=14, ge=1, le=90)


class PredictionRead(BaseModel):
    id: int
    product_id: int
    product_name: Optional[str] = None
    batch_id: int
    batch_code: Optional[str] = None
    predicted_demand: Decimal
    expected_surplus_quantity: Decimal
    prediction_horizon_hours: int
    model_version: str
    prediction_timestamp: datetime
    request_payload: Dict[str, Any]
    raw_response: Dict[str, Any]
    requested_by_id: Optional[int] = None
    created_at: datetime
