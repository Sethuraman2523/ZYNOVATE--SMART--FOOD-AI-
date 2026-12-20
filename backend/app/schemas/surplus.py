"""Surplus food assessment schemas."""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field


class SurplusAssessRequest(BaseModel):
    batch_id: Optional[int] = Field(
        default=None,
        gt=0,
        description="If omitted, assesses all active/near-expiry/markdown batches.",
    )


class SurplusRead(BaseModel):
    id: int
    product_id: int
    product_name: Optional[str] = None
    batch_id: int
    batch_code: Optional[str] = None
    prediction_id: Optional[int] = None
    recorded_quantity: Decimal
    predicted_demand: Optional[Decimal] = None
    expected_surplus: Decimal
    sold_quantity: Decimal
    donated_quantity: Decimal
    discarded_quantity: Decimal
    remaining_safe_hours: Decimal
    donation_eligible: bool
    ineligibility_reason: Optional[str] = None
    status: str
    assessed_at: datetime
    assessed_by_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime
