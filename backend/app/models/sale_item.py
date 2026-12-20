"""Sale line item ORM model."""

from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class SaleItem(Base, TimestampMixin):
    """Individual batch-linked line item inside a Sale."""

    __tablename__ = "sale_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_sale_items_qty_positive"),
        CheckConstraint("original_unit_price > 0", name="ck_sale_items_orig_price_positive"),
        CheckConstraint("applied_unit_price >= 0", name="ck_sale_items_applied_price_non_negative"),
        CheckConstraint(
            "discount_percentage >= 0 AND discount_percentage <= 100",
            name="ck_sale_items_discount_range",
        ),
        CheckConstraint("line_total >= 0", name="ck_sale_items_line_total_non_negative"),
        Index("ix_sale_items_product_created", "product_id", "created_at"),
        Index("ix_sale_items_batch_created", "batch_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sale_id: Mapped[int] = mapped_column(
        ForeignKey("sales.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("batches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    original_unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    applied_unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount_percentage: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00")
    )
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    is_markdown: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    sale: Mapped["Sale"] = relationship("Sale", back_populates="items")
