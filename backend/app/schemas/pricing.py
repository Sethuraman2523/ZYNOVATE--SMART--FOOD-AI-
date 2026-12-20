"""Dynamic pricing recommendation, approval, and history schemas."""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field


class PricingRecommendRequest(BaseModel):
    batch_id: int = Field(gt=0)
    prediction_id: Optional[int] = Field(default=None, gt=0)
    predicted_demand_override: Optional[Decimal] = Field(
        default=None,
        ge=0,
        description="Optional explicit demand input; otherwise uses latest stored ML prediction.",
    )


class PricingApprovalRequest(BaseModel):
    approved_price: Optional[Decimal] = Field(
        default=None,
        gt=0,
        description="Defaults to the recommended_price if omitted.",
    )
    reason: Optional[str] = Field(default=None, max_length=500)


class PricingRejectionRequest(BaseModel):
    rejection_reason: str = Field(min_length=3, max_length=500)


class ManualPriceUpdateRequest(BaseModel):
    batch_id: int = Field(gt=0)
    new_price: Decimal = Field(gt=0)
    reason: str = Field(min_length=3, max_length=500)


class PriceHistoryRead(BaseModel):
    id: int
    product_id: int
    product_name: Optional[str] = None
    batch_id: int
    batch_code: Optional[str] = None
    prediction_id: Optional[int] = None
    previous_price: Decimal
    recommended_price: Decimal
    approved_price: Optional[Decimal] = None
    discount_percentage: Decimal
    expected_sales: Optional[Decimal] = None
    expected_revenue: Optional[Decimal] = None
    expected_remaining_stock: Optional[Decimal] = None
    optimization_timestamp: Optional[datetime] = None
    status: str
    source: str
    reason: Optional[str] = None
    rejection_reason: Optional[str] = None
    requested_by_id: Optional[int] = None
    approved_by_id: Optional[int] = None
    approved_at: Optional[datetime] = None
    handling_duration_seconds: Optional[int] = None
    created_at: datetime
