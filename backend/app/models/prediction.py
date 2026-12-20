"""ML demand prediction ORM model."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class Prediction(Base, TimestampMixin):
    """Stored demand forecast produced by the external ML model service."""

    __tablename__ = "predictions"
    __table_args__ = (
        CheckConstraint("predicted_demand >= 0", name="ck_predictions_demand_non_negative"),
        CheckConstraint(
            "expected_surplus_quantity >= 0",
            name="ck_predictions_surplus_non_negative",
        ),
        CheckConstraint("prediction_horizon_hours > 0", name="ck_predictions_horizon_positive"),
        Index("ix_predictions_batch_ts", "batch_id", "prediction_timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("batches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    predicted_demand: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    expected_surplus_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    prediction_horizon_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    prediction_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    request_payload: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    raw_response: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    requested_by_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
