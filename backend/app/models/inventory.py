"""Inventory and InventoryMovement ORM models."""

import enum
from decimal import Decimal
from typing import Optional

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class InventoryMovementType(str, enum.Enum):
    """Types of inventory stock movements."""

    STOCK_IN = "STOCK_IN"
    SALE = "SALE"
    ADJUSTMENT = "ADJUSTMENT"
    DONATION_HANDOVER = "DONATION_HANDOVER"
    EXPIRED_DISCARD = "EXPIRED_DISCARD"
    RECALL_BLOCK = "RECALL_BLOCK"


class Inventory(Base, TimestampMixin):
    """Aggregated real-time inventory position per product."""

    __tablename__ = "inventory"
    __table_args__ = (
        CheckConstraint("total_quantity >= 0", name="ck_inventory_total_non_negative"),
        CheckConstraint("available_quantity >= 0", name="ck_inventory_available_non_negative"),
        CheckConstraint("reserved_quantity >= 0", name="ck_inventory_reserved_non_negative"),
        CheckConstraint(
            "available_quantity + reserved_quantity <= total_quantity",
            name="ck_inventory_sum_valid",
        ),
        CheckConstraint("low_stock_threshold >= 0", name="ck_inventory_threshold_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    total_quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("0.000")
    )
    available_quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("0.000")
    )
    reserved_quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("0.000")
    )
    low_stock_threshold: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("10.000")
    )

    product: Mapped["Product"] = relationship("Product", back_populates="inventory")


class InventoryMovement(Base, TimestampMixin):
    """Immutable ledger of every inventory stock change."""

    __tablename__ = "inventory_movements"
    __table_args__ = (
        CheckConstraint(
            "movement_type IN ('STOCK_IN', 'SALE', 'ADJUSTMENT', 'DONATION_HANDOVER', 'EXPIRED_DISCARD', 'RECALL_BLOCK')",
            name="ck_inventory_movements_type",
        ),
        CheckConstraint("balance_after >= 0", name="ck_inventory_movements_balance_non_negative"),
        Index("ix_inv_movements_product_created", "product_id", "created_at"),
        Index("ix_inv_movements_batch_created", "batch_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    batch_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("batches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    movement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    balance_after: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    reference_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    reference_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    performed_by_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
