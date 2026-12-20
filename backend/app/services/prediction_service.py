"""ML demand prediction orchestration service.

Prepares historical feature payloads from PostgreSQL, calls the external ML client,
strictly validates responses, and stores predictions without ever inventing fake outputs.
"""

from datetime import timedelta
from typing import Optional

import pandas as pd
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.ml_client import (
    MLClient,
    MLDiscountHistoryPoint,
    MLHistoricalSalePoint,
    MLPredictionRequest,
    MLServiceError,
)
from app.models.batch import Batch
from app.models.prediction import Prediction
from app.models.price_history import PriceChangeStatus, PriceHistory
from app.models.sale import Sale
from app.models.sale_item import SaleItem
from app.services.audit_service import record_audit_log
from app.utils.datetime_utils import remaining_hours, utc_now
from app.utils.validators import round_quantity


class PredictionService:
    """Orchestrates communication with the external ML demand forecasting service."""

    def __init__(self, ml_client: MLClient | None = None) -> None:
        self.ml_client = ml_client or MLClient()

    def build_ml_payload(
        self,
        db: Session,
        batch: Batch,
        *,
        prediction_horizon_hours: int = 6,
        lookback_days: int = 14,
    ) -> MLPredictionRequest:
        """Build a clean ML feature payload from actual PostgreSQL records."""
        now = utc_now()
        since = now - timedelta(days=lookback_days)

        # Historical sales aggregated daily via Pandas
        sale_rows = db.execute(
            select(
                Sale.sold_at,
                SaleItem.quantity,
                SaleItem.applied_unit_price,
            )
            .join(Sale, Sale.id == SaleItem.sale_id)
            .where(SaleItem.product_id == batch.product_id, Sale.sold_at >= since)
        ).all()

        historical_sales: list[MLHistoricalSalePoint] = []
        if sale_rows:
            df = pd.DataFrame(
                [
                    {
                        "sold_at": r.sold_at,
                        "qty": float(r.quantity),
                        "price": float(r.applied_unit_price),
                    }
                    for r in sale_rows
                ]
            )
            df["date"] = pd.to_datetime(df["sold_at"], utc=True).dt.strftime("%Y-%m-%d")
            grouped = df.groupby("date", as_index=False).agg(
                quantity_sold=("qty", "sum"),
                avg_price=("price", "mean"),
            )
            historical_sales = [
                MLHistoricalSalePoint(
                    date=str(row["date"]),
                    quantity_sold=round(float(row["quantity_sold"]), 3),
                    avg_price=round(float(row["avg_price"]), 2),
                )
                for row in grouped.sort_values("date").to_dict(orient="records")
            ]

        # Discount history for this product/batch
        price_rows = db.scalars(
            select(PriceHistory)
            .where(
                PriceHistory.product_id == batch.product_id,
                PriceHistory.status == PriceChangeStatus.APPROVED.value,
                PriceHistory.approved_at.is_not(None),
            )
            .order_by(PriceHistory.approved_at.desc())
            .limit(20)
        ).all()

        discount_history = [
            MLDiscountHistoryPoint(
                timestamp=ph.approved_at.isoformat(),
                previous_price=float(ph.previous_price),
                new_price=float(ph.approved_price or ph.recommended_price),
                discount_percentage=float(ph.discount_percentage),
            )
            for ph in price_rows
            if ph.approved_at is not None
        ]

        category_name: Optional[str] = None
        if batch.product and getattr(batch.product, "category", None):
            category_name = batch.product.category.name

        return MLPredictionRequest(
            product_id=batch.product_id,
            batch_id=batch.id,
            current_quantity=float(batch.remaining_quantity),
            original_price=float(batch.original_price),
            current_price=float(batch.current_price),
            historical_sales=historical_sales,
            hour_of_day=now.hour,
            day_of_week=now.weekday(),
            remaining_shelf_life_hours=max(0.0, remaining_hours(batch.expires_at, now)),
            prediction_horizon_hours=prediction_horizon_hours,
            discount_history=discount_history,
            product_category=category_name,
        )

    async def request_prediction(
        self,
        db: Session,
        *,
        batch_id: int,
        prediction_horizon_hours: int,
        lookback_days: int,
        actor_id: int,
        ip_address: Optional[str] = None,
    ) -> Prediction:
        """Fetch and store a live demand prediction for a batch."""
        batch = db.get(Batch, batch_id)
        if batch is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Batch not found.",
            )

        payload = self.build_ml_payload(
            db,
            batch,
            prediction_horizon_hours=prediction_horizon_hours,
            lookback_days=lookback_days,
        )

        try:
            ml_response, raw_response = await self.ml_client.predict(payload)
        except MLServiceError as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail={"code": "ML_SERVICE_UNAVAILABLE", "message": exc.message},
            ) from exc

        record = Prediction(
            product_id=batch.product_id,
            batch_id=batch.id,
            predicted_demand=round_quantity(ml_response.predicted_demand),
            expected_surplus_quantity=round_quantity(ml_response.expected_surplus_quantity),
            prediction_horizon_hours=ml_response.prediction_horizon_hours,
            model_version=ml_response.model_version,
            prediction_timestamp=ml_response.prediction_timestamp,
            request_payload=payload.model_dump(mode="json"),
            raw_response=raw_response,
            requested_by_id=actor_id,
        )
        db.add(record)
        db.flush()

        record_audit_log(
            db,
            actor_id=actor_id,
            action="PREDICTION_CREATED",
            entity_type="PREDICTION",
            entity_id=record.id,
            details={
                "batch_id": batch.id,
                "model_version": record.model_version,
                "predicted_demand": str(record.predicted_demand),
                "expected_surplus": str(record.expected_surplus_quantity),
            },
            ip_address=ip_address,
        )
        db.commit()
        db.refresh(record)
        return record
