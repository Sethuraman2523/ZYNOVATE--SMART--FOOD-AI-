"""Surplus food assessment ORM model."""

import enum
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class SurplusStatus(str, enum.Enum):
    """Lifecycle status of an identified surplus record."""

    IDENTIFIED = "IDENTIFIED"
    MARKDOWN_ACTIVE = "MARKDOWN_ACTIVE"
    DONATION_ELIGIBLE = "DONATION_ELIGIBLE"
    PARTIALLY_CLEARED = "PARTIALLY_CLEARED"
    CLEARED = "CLEARED"
    DISCARDED = "DISCARDED"
    BLOCKED_SAFETY = "BLOCKED_SAFETY"


class SurplusRecord(Base, TimestampMixin):
    """Snapshot tracking surplus assessment and final clearance disposition."""

    __tablename__ = "surplus_records"
    __table_args__ = (
        CheckConstraint("recorded_quantity >= 0", name="ck_surplus_recorded_non_negative"),
        CheckConstraint("expected_surplus >= 0", name="ck_surplus_expected_non_negative"),
        CheckConstraint("sold_quantity >= 0", name="ck_surplus_sold_non_negative"),
        CheckConstraint("donated_quantity >= 0", name="ck_surplus_donated_non_negative"),
        CheckConstraint("discarded_quantity >= 0", name="ck_surplus_discarded_non_negative"),
        CheckConstraint(
            "status IN ('IDENTIFIED', 'MARKDOWN_ACTIVE', 'DONATION_ELIGIBLE', 'PARTIALLY_CLEARED', 'CLEARED', 'DISCARDED', 'BLOCKED_SAFETY')",
            name="ck_surplus_valid_status",
        ),
        Index("ix_surplus_batch_assessed", "batch_id", "assessed_at"),
        Index("ix_surplus_eligible_status", "donation_eligible", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("batches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    prediction_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("predictions.id", ondelete="SET NULL"), nullable=True
    )
    recorded_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    predicted_demand: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 3), nullable=True)
    expected_surplus: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    sold_quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("0.000")
    )
    donated_quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("0.000")
    )
    discarded_quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("0.000")
    )
    remaining_safe_hours: Mapped[float] = mapped_column(Numeric(8, 2), nullable=False)
    donation_eligible: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ineligibility_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=SurplusStatus.IDENTIFIED.value
    )
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    assessed_by_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
