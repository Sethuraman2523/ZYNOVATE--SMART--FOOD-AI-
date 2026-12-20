"""Shared validation helpers."""

from decimal import Decimal, ROUND_HALF_UP


def round_money(value: Decimal | float | int | str) -> Decimal:
    """Quantize monetary values to 2 decimal places using ROUND_HALF_UP."""
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def round_quantity(value: Decimal | float | int | str) -> Decimal:
    """Quantize quantities to 3 decimal places to support weight-based units."""
    return Decimal(str(value)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def normalize_sku(sku: str) -> str:
    """Normalize product SKU codes to uppercase trimmed form."""
    return sku.strip().upper()


def calculate_discount_percentage(original_price: Decimal, selling_price: Decimal) -> Decimal:
    """Compute percentage discount bounded safely with two-decimal precision."""
    if original_price <= Decimal("0"):
        return Decimal("0.00")
    raw = ((original_price - selling_price) / original_price) * Decimal("100")
    return raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
