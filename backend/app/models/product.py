"""Product ORM model."""

from decimal import Decimal
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class Product(Base, TimestampMixin):
    """Master food product definition and pricing/safety policy bounds."""

    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("original_price > 0", name="ck_products_original_price_positive"),
        CheckConstraint("min_selling_price >= 0", name="ck_products_min_price_non_negative"),
        CheckConstraint(
            "min_selling_price <= original_price",
            name="ck_products_min_price_lte_original",
        ),
        CheckConstraint(
            "max_discount_percent >= 0 AND max_discount_percent <= 100",
            name="ck_products_max_discount_range",
        ),
        CheckConstraint(
            "default_safe_cutoff_minutes >= 0",
            name="ck_products_cutoff_non_negative",
        ),
        CheckConstraint(
            "low_stock_threshold >= 0",
            name="ck_products_low_stock_non_negative",
        ),
        Index("ix_products_category_active", "category_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    sku: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    category_id: Mapped[int] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    unit: Mapped[str] = mapped_column(String(32), nullable=False, default="unit")
    original_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    min_selling_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    max_discount_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("50.00")
    )
    storage_info: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    default_safe_cutoff_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    low_stock_threshold: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("10.000")
    )
    is_recalled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    recall_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    category: Mapped["Category"] = relationship("Category", back_populates="products")
    inventory: Mapped[Optional["Inventory"]] = relationship(
        "Inventory", back_populates="product", uselist=False, cascade="all, delete-orphan"
    )
    batches: Mapped[List["Batch"]] = relationship("Batch", back_populates="product")
