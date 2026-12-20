"""Sales transaction and reporting schemas."""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field


class SaleItemCreate(BaseModel):
    batch_id: int = Field(gt=0)
    quantity: Decimal = Field(gt=0)
    unit_price_override: Optional[Decimal] = Field(
        default=None,
        ge=0,
        description="Optional price override; must match approved selling price or pass bounds.",
    )


class SaleCreate(BaseModel):
    items: List[SaleItemCreate] = Field(min_length=1)
    customer_reference: Optional[str] = Field(default=None, max_length=120)
    payment_method: str = Field(default="CARD", min_length=2, max_length=32)
    notes: Optional[str] = Field(default=None, max_length=500)


class SaleItemRead(BaseModel):
    id: int
    product_id: int
    product_name: Optional[str] = None
    batch_id: int
    batch_code: Optional[str] = None
    quantity: Decimal
    original_unit_price: Decimal
    applied_unit_price: Decimal
    discount_percentage: Decimal
    line_total: Decimal
    is_markdown: bool

    model_config = {"from_attributes": True}


class SaleRead(BaseModel):
    id: int
    sale_number: str
    cashier_id: Optional[int] = None
    customer_reference: Optional[str] = None
    payment_method: str
    total_items: Decimal
    gross_amount: Decimal
    discount_amount: Decimal
    total_amount: Decimal
    markdown_revenue: Decimal
    sold_at: datetime
    notes: Optional[str] = None
    items: List[SaleItemRead] = Field(default_factory=list)
    created_at: datetime


class ProductSalesReportItem(BaseModel):
    product_id: int
    product_name: str
    sku: str
    units_sold: Decimal
    gross_revenue: Decimal
    net_revenue: Decimal
    markdown_revenue: Decimal
    discount_total: Decimal
    transactions_count: int


class SalesSummaryBucket(BaseModel):
    bucket: str
    transactions_count: int
    units_sold: Decimal
    gross_revenue: Decimal
    net_revenue: Decimal
    markdown_revenue: Decimal
