"""Database-driven analytics schemas distinguishing measured, estimated, and predicted values."""

from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel


class MeasuredMetrics(BaseModel):
    total_products: int
    active_products: int
    total_available_inventory: Decimal
    total_units_sold: Decimal
    total_sales_revenue: Decimal
    gross_sales_revenue: Decimal
    total_discounts_given: Decimal
    revenue_from_markdown_sales: Decimal
    safely_sold_markdown_quantity: Decimal
    safely_donated_quantity: Decimal
    discarded_quantity: Decimal
    avg_staff_markdown_handling_seconds: Optional[float] = None


class PredictedMetrics(BaseModel):
    predicted_surplus_total: Decimal
    latest_predictions_count: int


class EstimatedMetrics(BaseModel):
    waste_reduction_percentage: Decimal
    revenue_recovery_percentage: Decimal
    methodology_note: str


class AnalyticsOverviewResponse(BaseModel):
    period: str
    measured: MeasuredMetrics
    predicted: PredictedMetrics
    estimated: EstimatedMetrics


class AnalyticsTimeBucket(BaseModel):
    period_label: str
    transactions_count: int
    units_sold: Decimal
    total_revenue: Decimal
    markdown_revenue: Decimal
    donated_quantity: Decimal
    discarded_quantity: Decimal


class AnalyticsSummaryResponse(BaseModel):
    granularity: str
    buckets: List[AnalyticsTimeBucket]
