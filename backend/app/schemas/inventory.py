"""Inventory and InventoryMovement schemas."""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.models.inventory import InventoryMovementType


class InventoryRead(BaseModel):
    id: int
    product_id: int
    product_name: Optional[str] = None
    sku: Optional[str] = None
    unit: Optional[str] = None
    total_quantity: Decimal
    available_quantity: Decimal
    reserved_quantity: Decimal
    low_stock_threshold: Decimal
    is_low_stock: bool
    updated_at: datetime


class InventoryThresholdUpdate(BaseModel):
    low_stock_threshold: Decimal = Field(ge=0)


class StockAdjustmentRequest(BaseModel):
    product_id: int = Field(gt=0)
    batch_id: Optional[int] = Field(default=None, gt=0)
    movement_type: InventoryMovementType = Field(default=InventoryMovementType.ADJUSTMENT)
    quantity_delta: Decimal
    notes: str = Field(min_length=3, max_length=500)

    @field_validator("quantity_delta")
    @classmethod
    def must_be_non_zero(cls, value: Decimal) -> Decimal:
        if value == Decimal("0"):
            raise ValueError("quantity_delta must not be zero.")
        return value


class InventoryMovementRead(BaseModel):
    id: int
    product_id: int
    batch_id: Optional[int] = None
    movement_type: str
    quantity_delta: Decimal
    balance_after: Decimal
    reference_type: Optional[str] = None
    reference_id: Optional[int] = None
    notes: Optional[str] = None
    performed_by_id: Optional[int] = None
    created_at: datetime

    model_config = {"from_attributes": True}
