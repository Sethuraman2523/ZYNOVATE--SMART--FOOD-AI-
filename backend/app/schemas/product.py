"""Category and Product schemas."""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field, model_validator


class CategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: Optional[str] = Field(default=None, max_length=255)


class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    description: Optional[str] = Field(default=None, max_length=255)
    is_active: Optional[bool] = None


class CategoryRead(BaseModel):
    id: int
    name: str
    slug: str
    description: Optional[str] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProductCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    sku: str = Field(min_length=2, max_length=64)
    category_id: int = Field(gt=0)
    description: Optional[str] = None
    unit: str = Field(default="unit", min_length=1, max_length=32)
    original_price: Decimal = Field(gt=0)
    min_selling_price: Decimal = Field(ge=0)
    max_discount_percent: Decimal = Field(default=Decimal("50.00"), ge=0, le=100)
    storage_info: Optional[str] = Field(default=None, max_length=255)
    default_safe_cutoff_minutes: int = Field(default=60, ge=0)
    low_stock_threshold: Decimal = Field(default=Decimal("10.000"), ge=0)

    @model_validator(mode="after")
    def check_price_bounds(self) -> "ProductCreate":
        if self.min_selling_price > self.original_price:
            raise ValueError("min_selling_price cannot exceed original_price.")
        return self


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    category_id: Optional[int] = Field(default=None, gt=0)
    description: Optional[str] = None
    unit: Optional[str] = Field(default=None, min_length=1, max_length=32)
    original_price: Optional[Decimal] = Field(default=None, gt=0)
    min_selling_price: Optional[Decimal] = Field(default=None, ge=0)
    max_discount_percent: Optional[Decimal] = Field(default=None, ge=0, le=100)
    storage_info: Optional[str] = Field(default=None, max_length=255)
    default_safe_cutoff_minutes: Optional[int] = Field(default=None, ge=0)
    low_stock_threshold: Optional[Decimal] = Field(default=None, ge=0)
    is_active: Optional[bool] = None
    is_recalled: Optional[bool] = None
    recall_reason: Optional[str] = Field(default=None, max_length=255)


class ProductRead(BaseModel):
    id: int
    name: str
    sku: str
    category_id: int
    category_name: Optional[str] = None
    description: Optional[str] = None
    unit: str
    original_price: Decimal
    min_selling_price: Decimal
    max_discount_percent: Decimal
    storage_info: Optional[str] = None
    default_safe_cutoff_minutes: int
    low_stock_threshold: Decimal
    is_recalled: bool
    recall_reason: Optional[str] = None
    is_active: bool
    available_quantity: Decimal = Decimal("0.000")
    created_at: datetime
    updated_at: datetime
