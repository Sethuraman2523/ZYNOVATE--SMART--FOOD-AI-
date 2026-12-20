"""Batch and food safety validation schemas."""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field, model_validator


class BatchCreate(BaseModel):
    batch_code: str = Field(min_length=2, max_length=80)
    product_id: int = Field(gt=0)
    initial_quantity: Decimal = Field(gt=0)
    unit_cost: Optional[Decimal] = Field(default=None, ge=0)
    original_price: Optional[Decimal] = Field(default=None, gt=0)
    manufactured_at: Optional[datetime] = None
    expires_at: datetime
    safe_selling_cutoff_at: Optional[datetime] = None
    storage_location: Optional[str] = Field(default=None, max_length=120)
    is_safety_verified: bool = False
    safety_notes: Optional[str] = None

    @model_validator(mode="after")
    def validate_dates(self) -> "BatchCreate":
        if self.safe_selling_cutoff_at and self.safe_selling_cutoff_at > self.expires_at:
            raise ValueError("safe_selling_cutoff_at must not be later than expires_at.")
        if self.manufactured_at and self.manufactured_at > self.expires_at:
            raise ValueError("manufactured_at must not be later than expires_at.")
        return self


class BatchUpdate(BaseModel):
    unit_cost: Optional[Decimal] = Field(default=None, ge=0)
    expires_at: Optional[datetime] = None
    safe_selling_cutoff_at: Optional[datetime] = None
    storage_location: Optional[str] = Field(default=None, max_length=120)
    safety_notes: Optional[str] = None


class BatchSafetyAction(BaseModel):
    notes: Optional[str] = Field(default=None, max_length=500)


class BatchDiscardRequest(BaseModel):
    quantity: Optional[Decimal] = Field(default=None, gt=0)
    reason: str = Field(min_length=3, max_length=500)


class SafetyEvaluationResult(BaseModel):
    batch_id: int
    batch_code: str
    product_id: int
    can_sell: bool
    can_markdown: bool
    can_donate: bool
    is_expired: bool
    is_cutoff_reached: bool
    is_near_expiry: bool
    remaining_minutes_to_cutoff: float
    remaining_hours_to_expiry: float
    reasons: List[str] = Field(default_factory=list)


class BatchRead(BaseModel):
    id: int
    batch_code: str
    product_id: int
    product_name: Optional[str] = None
    sku: Optional[str] = None
    initial_quantity: Decimal
    remaining_quantity: Decimal
    unit_cost: Optional[Decimal] = None
    original_price: Decimal
    current_price: Decimal
    manufactured_at: Optional[datetime] = None
    expires_at: datetime
    safe_selling_cutoff_at: datetime
    status: str
    is_safety_verified: bool
    verified_by_id: Optional[int] = None
    verified_at: Optional[datetime] = None
    is_recalled: bool
    is_unsafe: bool
    safety_notes: Optional[str] = None
    storage_location: Optional[str] = None
    markdown_started_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
