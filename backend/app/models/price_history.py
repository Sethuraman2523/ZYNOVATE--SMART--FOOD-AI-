"""Price recommendation and immutable price change history ORM model."""

import enum
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class PriceChangeStatus(str, enum.Enum):
    """Workflow status of a dynamic pricing entry."""

    RECOMMENDED = "RECOMMENDED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    AUTO_BLOCKED_SAFETY = "AUTO_BLOCKED_SAFETY"


class PriceHistory(Base, TimestampMixin):
    """Audit trail for every pricing recommendation, approval, rejection, and change."""

    __tablename__ = "price_history"
    __table_args__ = (
        CheckConstraint("previous_price >= 0", name="ck_price_history_prev_non_negative"),
        CheckConstraint("recommended_price >= 0", name="ck_price_history_rec_non_negative"),
        CheckConstraint(
            "approved_price IS NULL OR approved_price >= 0",
            name="ck_price_history_app_non_negative",
        ),
        CheckConstraint(
            "discount_percentage >= 0 AND discount_percentage <= 100",
            name="ck_price_history_discount_range",
        ),
        CheckConstraint(
            "status IN ('RECOMMENDED', 'APPROVED', 'REJECTED', 'AUTO_BLOCKED_SAFETY')",
            name="ck_price_history_valid_status",
        ),
        Index("ix_price_history_batch_created", "batch_id", "created_at"),
        Index("ix_price_history_status", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("batches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    prediction_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("predictions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    previous_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    recommended_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    approved_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    discount_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    expected_sales: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 3), nullable=True)
    expected_revenue: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    expected_remaining_stock: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 3), nullable=True)
    optimization_timestamp: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=PriceChangeStatus.RECOMMENDED.value
    )
    source: Mapped[str] = mapped_column(String(40), nullable=False, default="EXTERNAL_PRICING_ENGINE")
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    requested_by_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_by_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    handling_duration_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
