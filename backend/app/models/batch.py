"""Product Batch ORM model with expiry, cutoff, and food safety state."""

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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class BatchStatus(str, enum.Enum):
    """Lifecycle status of a product batch."""

    ACTIVE = "ACTIVE"
    NEAR_EXPIRY = "NEAR_EXPIRY"
    MARKDOWN = "MARKDOWN"
    CUTOFF_REACHED = "CUTOFF_REACHED"
    EXPIRED = "EXPIRED"
    DEPLETED = "DEPLETED"
    RECALLED = "RECALLED"
    UNSAFE = "UNSAFE"


class Batch(Base, TimestampMixin):
    """Individual stock batch with independent expiry and safe selling cutoff."""

    __tablename__ = "batches"
    __table_args__ = (
        CheckConstraint("initial_quantity > 0", name="ck_batches_initial_qty_positive"),
        CheckConstraint("remaining_quantity >= 0", name="ck_batches_remaining_qty_non_negative"),
        CheckConstraint(
            "remaining_quantity <= initial_quantity",
            name="ck_batches_remaining_lte_initial",
        ),
        CheckConstraint("original_price > 0", name="ck_batches_original_price_positive"),
        CheckConstraint("current_price >= 0", name="ck_batches_current_price_non_negative"),
        CheckConstraint(
            "unit_cost IS NULL OR unit_cost >= 0",
            name="ck_batches_unit_cost_non_negative",
        ),
        CheckConstraint(
            "safe_selling_cutoff_at <= expires_at",
            name="ck_batches_cutoff_lte_expiry",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'NEAR_EXPIRY', 'MARKDOWN', 'CUTOFF_REACHED', 'EXPIRED', 'DEPLETED', 'RECALLED', 'UNSAFE')",
            name="ck_batches_valid_status",
        ),
        Index("ix_batches_product_status", "product_id", "status"),
        Index("ix_batches_expiry_cutoff", "expires_at", "safe_selling_cutoff_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    batch_code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    initial_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    remaining_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit_cost: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    original_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    current_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    manufactured_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    safe_selling_cutoff_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=BatchStatus.ACTIVE.value)

    # Food safety & verification flags
    is_safety_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verified_by_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_recalled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_unsafe: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    safety_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    storage_location: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)

    # Operational timestamps
    markdown_started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_cutoff_alert_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_expiry_alert_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    product: Mapped["Product"] = relationship("Product", back_populates="batches")
