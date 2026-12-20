"""Sale transaction ORM model."""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class Sale(Base, TimestampMixin):
    """Completed retail/canteen sales transaction header."""

    __tablename__ = "sales"
    __table_args__ = (
        CheckConstraint("total_items > 0", name="ck_sales_total_items_positive"),
        CheckConstraint("gross_amount >= 0", name="ck_sales_gross_non_negative"),
        CheckConstraint("discount_amount >= 0", name="ck_sales_discount_non_negative"),
        CheckConstraint("total_amount >= 0", name="ck_sales_total_non_negative"),
        CheckConstraint("markdown_revenue >= 0", name="ck_sales_markdown_rev_non_negative"),
        Index("ix_sales_sold_at", "sold_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sale_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    cashier_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    customer_reference: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    payment_method: Mapped[str] = mapped_column(String(32), nullable=False, default="CARD")
    total_items: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    gross_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    markdown_revenue: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    sold_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    items: Mapped[List["SaleItem"]] = relationship(
        "SaleItem", back_populates="sale", cascade="all, delete-orphan"
    )
