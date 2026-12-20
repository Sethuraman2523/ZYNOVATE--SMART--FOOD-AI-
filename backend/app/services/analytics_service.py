"""Database-driven analytics service distinguishing measured, predicted, and estimated metrics."""

from datetime import timedelta
from decimal import Decimal

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.donation import Donation, DonationStatus
from app.models.inventory import Inventory, InventoryMovement, InventoryMovementType
from app.models.prediction import Prediction
from app.models.price_history import PriceChangeStatus, PriceHistory
from app.models.product import Product
from app.models.sale import Sale
from app.models.sale_item import SaleItem
from app.schemas.analytics import (
    AnalyticsOverviewResponse,
    AnalyticsSummaryResponse,
    AnalyticsTimeBucket,
    EstimatedMetrics,
    MeasuredMetrics,
    PredictedMetrics,
)
from app.utils.datetime_utils import utc_now
from app.utils.validators import round_money, round_quantity


def _period_to_days(period: str) -> int:
    mapping = {"daily": 1, "weekly": 7, "monthly": 30, "quarterly": 90, "all": 3650}
    return mapping.get(period.lower(), 30)


def compute_analytics_overview(db: Session, period: str = "monthly") -> AnalyticsOverviewResponse:
    """Compute real KPI overview strictly from PostgreSQL records."""
    days = _period_to_days(period)
    since = utc_now() - timedelta(days=days)

    total_products = int(db.scalar(select(func.count(Product.id))) or 0)
    active_products = int(
        db.scalar(select(func.count(Product.id)).where(Product.is_active.is_(True))) or 0
    )
    total_available = round_quantity(
        db.scalar(select(func.coalesce(func.sum(Inventory.available_quantity), 0))) or 0
    )

    sales_agg = db.execute(
        select(
            func.coalesce(func.sum(Sale.total_items), 0),
            func.coalesce(func.sum(Sale.total_amount), 0),
            func.coalesce(func.sum(Sale.gross_amount), 0),
            func.coalesce(func.sum(Sale.discount_amount), 0),
            func.coalesce(func.sum(Sale.markdown_revenue), 0),
        ).where(Sale.sold_at >= since)
    ).one()

    total_units_sold = round_quantity(sales_agg[0])
    total_sales_revenue = round_money(sales_agg[1])
    gross_sales_revenue = round_money(sales_agg[2])
    total_discounts_given = round_money(sales_agg[3])
    revenue_from_markdown_sales = round_money(sales_agg[4])

    safely_sold_markdown_qty = round_quantity(
        db.scalar(
            select(func.coalesce(func.sum(SaleItem.quantity), 0))
            .join(Sale, Sale.id == SaleItem.sale_id)
            .where(Sale.sold_at >= since, SaleItem.is_markdown.is_(True))
        )
        or 0
    )

    safely_donated_qty = round_quantity(
        db.scalar(
            select(func.coalesce(func.sum(Donation.quantity), 0)).where(
                Donation.status == DonationStatus.HANDED_OVER.value,
                Donation.handed_over_at >= since,
            )
        )
        or 0
    )

    discarded_raw = (
        db.scalar(
            select(func.coalesce(func.sum(func.abs(InventoryMovement.quantity_delta)), 0)).where(
                InventoryMovement.movement_type == InventoryMovementType.EXPIRED_DISCARD.value,
                InventoryMovement.created_at >= since,
            )
        )
        or 0
    )
    discarded_qty = round_quantity(discarded_raw)

    avg_handling = db.scalar(
        select(func.avg(PriceHistory.handling_duration_seconds)).where(
            PriceHistory.status == PriceChangeStatus.APPROVED.value,
            PriceHistory.approved_at >= since,
            PriceHistory.handling_duration_seconds.is_not(None),
        )
    )

    # Predicted metrics (clearly separated from measured values)
    pred_agg = db.execute(
        select(
            func.coalesce(func.sum(Prediction.expected_surplus_quantity), 0),
            func.count(Prediction.id),
        ).where(Prediction.prediction_timestamp >= since)
    ).one()
    predicted_surplus_total = round_quantity(pred_agg[0])
    predictions_count = int(pred_agg[1] or 0)

    # Estimated metrics derived mathematically from measured values
    rescued_qty = safely_sold_markdown_qty + safely_donated_qty
    at_risk_total = rescued_qty + discarded_qty
    if at_risk_total > 0:
        waste_reduction_pct = round_money((rescued_qty / at_risk_total) * Decimal("100"))
    else:
        waste_reduction_pct = Decimal("0.00")

    markdown_gross = round_money(
        db.scalar(
            select(func.coalesce(func.sum(SaleItem.original_unit_price * SaleItem.quantity), 0))
            .join(Sale, Sale.id == SaleItem.sale_id)
            .where(Sale.sold_at >= since, SaleItem.is_markdown.is_(True))
        )
        or 0
    )
    if markdown_gross > 0:
        revenue_recovery_pct = round_money((revenue_from_markdown_sales / markdown_gross) * Decimal("100"))
    else:
        revenue_recovery_pct = Decimal("0.00")

    return AnalyticsOverviewResponse(
        period=period,
        measured=MeasuredMetrics(
            total_products=total_products,
            active_products=active_products,
            total_available_inventory=total_available,
            total_units_sold=total_units_sold,
            total_sales_revenue=total_sales_revenue,
            gross_sales_revenue=gross_sales_revenue,
            total_discounts_given=total_discounts_given,
            revenue_from_markdown_sales=revenue_from_markdown_sales,
            safely_sold_markdown_quantity=safely_sold_markdown_qty,
            safely_donated_quantity=safely_donated_qty,
            discarded_quantity=discarded_qty,
            avg_staff_markdown_handling_seconds=round(float(avg_handling), 2)
            if avg_handling is not None
            else None,
        ),
        predicted=PredictedMetrics(
            predicted_surplus_total=predicted_surplus_total,
            latest_predictions_count=predictions_count,
        ),
        estimated=EstimatedMetrics(
            waste_reduction_percentage=waste_reduction_pct,
            revenue_recovery_percentage=revenue_recovery_pct,
            methodology_note=(
                "waste_reduction_percentage = (markdown_sold + donated) / "
                "(markdown_sold + donated + discarded) * 100. "
                "revenue_recovery_percentage = markdown_net_revenue / markdown_original_value * 100."
            ),
        ),
    )


def compute_time_series_summary(
    db: Session,
    granularity: str = "daily",
    days: int = 30,
) -> AnalyticsSummaryResponse:
    """Return daily, weekly, or monthly summaries built from real PostgreSQL rows."""
    since = utc_now() - timedelta(days=days)

    sales_rows = db.execute(
        select(Sale.sold_at, Sale.total_items, Sale.total_amount, Sale.markdown_revenue).where(
            Sale.sold_at >= since
        )
    ).all()

    donation_rows = db.execute(
        select(Donation.handed_over_at, Donation.quantity).where(
            Donation.status == DonationStatus.HANDED_OVER.value,
            Donation.handed_over_at >= since,
        )
    ).all()

    discard_rows = db.execute(
        select(InventoryMovement.created_at, InventoryMovement.quantity_delta).where(
            InventoryMovement.movement_type == InventoryMovementType.EXPIRED_DISCARD.value,
            InventoryMovement.created_at >= since,
        )
    ).all()

    def _bucket_label(ts_series: pd.Series) -> pd.Series:
        dt = pd.to_datetime(ts_series, utc=True)
        if granularity == "weekly":
            return dt.dt.strftime("%G-W%V")
        if granularity == "monthly":
            return dt.dt.strftime("%Y-%m")
        return dt.dt.strftime("%Y-%m-%d")

    merged: dict[str, dict] = {}

    if sales_rows:
        df_s = pd.DataFrame(
            [
                {
                    "ts": r.sold_at,
                    "units": float(r.total_items),
                    "rev": float(r.total_amount),
                    "md": float(r.markdown_revenue),
                }
                for r in sales_rows
            ]
        )
        df_s["label"] = _bucket_label(df_s["ts"])
        for row in (
            df_s.groupby("label", as_index=False)
            .agg(tx=("rev", "count"), units=("units", "sum"), rev=("rev", "sum"), md=("md", "sum"))
            .to_dict(orient="records")
        ):
            merged.setdefault(
                row["label"],
                {"tx": 0, "units": 0.0, "rev": 0.0, "md": 0.0, "don": 0.0, "disc": 0.0},
            )
            merged[row["label"]].update(
                tx=int(row["tx"]),
                units=float(row["units"]),
                rev=float(row["rev"]),
                md=float(row["md"]),
            )

    if donation_rows:
        df_d = pd.DataFrame([{"ts": r.handed_over_at, "qty": float(r.quantity)} for r in donation_rows])
        df_d["label"] = _bucket_label(df_d["ts"])
        for row in df_d.groupby("label", as_index=False).agg(qty=("qty", "sum")).to_dict(orient="records"):
            merged.setdefault(
                row["label"],
                {"tx": 0, "units": 0.0, "rev": 0.0, "md": 0.0, "don": 0.0, "disc": 0.0},
            )
            merged[row["label"]]["don"] = float(row["qty"])

    if discard_rows:
        df_x = pd.DataFrame(
            [{"ts": r.created_at, "qty": abs(float(r.quantity_delta))} for r in discard_rows]
        )
        df_x["label"] = _bucket_label(df_x["ts"])
        for row in df_x.groupby("label", as_index=False).agg(qty=("qty", "sum")).to_dict(orient="records"):
            merged.setdefault(
                row["label"],
                {"tx": 0, "units": 0.0, "rev": 0.0, "md": 0.0, "don": 0.0, "disc": 0.0},
            )
            merged[row["label"]]["disc"] = float(row["qty"])

    buckets = [
        AnalyticsTimeBucket(
            period_label=label,
            transactions_count=vals["tx"],
            units_sold=round_quantity(vals["units"]),
            total_revenue=round_money(vals["rev"]),
            markdown_revenue=round_money(vals["md"]),
            donated_quantity=round_quantity(vals["don"]),
            discarded_quantity=round_quantity(vals["disc"]),
        )
        for label, vals in sorted(merged.items())
    ]

    return AnalyticsSummaryResponse(granularity=granularity, buckets=buckets)
