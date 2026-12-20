"""Donation workflow ORM model."""

import enum
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class DonationStatus(str, enum.Enum):
    """Required donation lifecycle states."""

    AVAILABLE = "AVAILABLE"
    REQUESTED = "REQUESTED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    COLLECTED = "COLLECTED"
    HANDED_OVER = "HANDED_OVER"
    CANCELLED = "CANCELLED"


class Donation(Base, TimestampMixin):
    """Tracks food donation requests, partner acceptance, pickup, and handover."""

    __tablename__ = "donations"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_donations_qty_positive"),
        CheckConstraint(
            "status IN ('AVAILABLE', 'REQUESTED', 'ACCEPTED', 'REJECTED', 'COLLECTED', 'HANDED_OVER', 'CANCELLED')",
            name="ck_donations_valid_status",
        ),
        Index("ix_donations_status_created", "status", "created_at"),
        Index("ix_donations_partner_status", "partner_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    donation_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    surplus_record_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("surplus_records.id", ondelete="SET NULL"), nullable=True, index=True
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("batches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    partner_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("donation_partners.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=DonationStatus.AVAILABLE.value
    )
    scheduled_pickup_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    requested_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    rejected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    collected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    handed_over_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    staff_verified_by_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    handover_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
