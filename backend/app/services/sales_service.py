"""Transactional sales service with concurrency locking and food safety checks."""

import uuid
from decimal import Decimal
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, joinedload

from app.models.batch import Batch, BatchStatus
from app.models.donation import Donation, DonationStatus
from app.models.inventory import InventoryMovement, InventoryMovementType
from app.models.product import Product
from app.models.sale import Sale
from app.models.sale_item import SaleItem
from app.models.surplus import SurplusRecord
from app.schemas.sale import ProductSalesReportItem, SaleCreate, SalesSummaryBucket
from app.services.audit_service import record_audit_log
from app.services.inventory_service import get_or_create_inventory
from app.services.safety_service import SafetyService
from app.utils.datetime_utils import utc_now
from app.utils.validators import calculate_discount_percentage, round_money, round_quantity
from app.websocket.manager import ws_manager


def _generate_sale_number() -> str:
    return f"SALE-{utc_now().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"


def create_sale(
    db: Session,
    payload: SaleCreate,
    cashier_id: int,
    ip_address: Optional[str] = None,
) -> Sale:
    """Record a multi-item sale atomically with row-level locking and safety enforcement."""
    now = utc_now()
    # Sort batch IDs to avoid deadlocks under concurrent transactions
    requested_batch_ids = sorted({item.batch_id for item in payload.items})

    batches_by_id = {
        b.id: b
        for b in db.scalars(
            select(Batch)
            .where(Batch.id.in_(requested_batch_ids))
            .with_for_update()
            .order_by(Batch.id.asc())
        ).all()
    }

    missing = [bid for bid in requested_batch_ids if bid not in batches_by_id]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Batch(es) not found: {missing}",
        )

    product_ids = sorted({b.product_id for b in batches_by_id.values()})
    products_by_id = {
        p.id: p
        for p in db.scalars(select(Product).where(Product.id.in_(product_ids))).all()
    }

    # Aggregate requested quantities per batch to catch duplicate line items exceeding stock
    qty_per_batch: dict[int, Decimal] = {}
    for item in payload.items:
        qty = round_quantity(item.quantity)
        qty_per_batch[item.batch_id] = qty_per_batch.get(item.batch_id, Decimal("0.000")) + qty

    for bid, total_req_qty in qty_per_batch.items():
        batch = batches_by_id[bid]
        product = products_by_id[batch.product_id]
        # Food safety check MUST run before every sale
        SafetyService.assert_can_sell(batch, product, now)
        reserved_for_donation = round_quantity(
            db.scalar(
                select(func.coalesce(func.sum(Donation.quantity), 0)).where(
                    Donation.batch_id == bid,
                    Donation.status.in_(
                        [
                            DonationStatus.AVAILABLE.value,
                            DonationStatus.REQUESTED.value,
                            DonationStatus.ACCEPTED.value,
                            DonationStatus.COLLECTED.value,
                        ]
                    ),
                )
            )
            or 0
        )
        sellable_qty = round_quantity(batch.remaining_quantity - reserved_for_donation)
        if sellable_qty < total_req_qty:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Insufficient unreserved stock for batch {batch.batch_code}. "
                    f"Sellable: {sellable_qty} (remaining: {batch.remaining_quantity}, "
                    f"reserved for donation: {reserved_for_donation}), requested: {total_req_qty}."
                ),
            )

    gross_amount = Decimal("0.00")
    total_amount = Decimal("0.00")
    markdown_revenue = Decimal("0.00")
    total_items = Decimal("0.000")
    sale_items: List[SaleItem] = []

    for item in payload.items:
        batch = batches_by_id[item.batch_id]
        product = products_by_id[batch.product_id]
        qty = round_quantity(item.quantity)

        if item.unit_price_override is not None:
            applied_price = round_money(item.unit_price_override)
            # Store-approved pricing rules still apply on explicit overrides
            if applied_price < product.min_selling_price:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=(
                        f"Price override {applied_price} is below minimum approved selling price "
                        f"{product.min_selling_price} for product {product.sku}."
                    ),
                )
            if applied_price > batch.original_price:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Price override {applied_price} exceeds original price {batch.original_price}.",
                )
        else:
            applied_price = round_money(batch.current_price)

        orig_price = round_money(batch.original_price)
        line_gross = round_money(orig_price * qty)
        line_total = round_money(applied_price * qty)
        discount_pct = calculate_discount_percentage(orig_price, applied_price)
        if discount_pct < Decimal("0"):
            discount_pct = Decimal("0.00")
        is_markdown = applied_price < orig_price

        gross_amount += line_gross
        total_amount += line_total
        total_items += qty
        if is_markdown:
            markdown_revenue += line_total

        sale_items.append(
            SaleItem(
                product_id=product.id,
                batch_id=batch.id,
                quantity=qty,
                original_unit_price=orig_price,
                applied_unit_price=applied_price,
                discount_percentage=discount_pct,
                line_total=line_total,
                is_markdown=is_markdown,
            )
        )

    discount_amount = max(Decimal("0.00"), round_money(gross_amount - total_amount))

    sale = Sale(
        sale_number=_generate_sale_number(),
        cashier_id=cashier_id,
        customer_reference=payload.customer_reference,
        payment_method=payload.payment_method.upper(),
        total_items=round_quantity(total_items),
        gross_amount=round_money(gross_amount),
        discount_amount=discount_amount,
        total_amount=round_money(total_amount),
        markdown_revenue=round_money(markdown_revenue),
        sold_at=now,
        notes=payload.notes,
        items=sale_items,
    )
    db.add(sale)
    db.flush()

    # Deduct inventory & batch quantities transactionally
    inventory_updates = []
    for item in sale_items:
        batch = batches_by_id[item.batch_id]
        product = products_by_id[item.product_id]
        batch.remaining_quantity = round_quantity(batch.remaining_quantity - item.quantity)
        if batch.remaining_quantity == Decimal("0"):
            batch.status = BatchStatus.DEPLETED.value

        inv = get_or_create_inventory(db, product, lock=True)
        inv.total_quantity = max(Decimal("0.000"), round_quantity(inv.total_quantity - item.quantity))
        inv.available_quantity = max(
            Decimal("0.000"), round_quantity(inv.available_quantity - item.quantity)
        )

        db.add(
            InventoryMovement(
                product_id=product.id,
                batch_id=batch.id,
                movement_type=InventoryMovementType.SALE.value,
                quantity_delta=-item.quantity,
                balance_after=inv.available_quantity,
                reference_type="SALE",
                reference_id=sale.id,
                notes=f"Sold via {sale.sale_number}",
                performed_by_id=cashier_id,
            )
        )

        # Track sold quantity on latest open surplus record if present
        latest_surplus = db.scalar(
            select(SurplusRecord)
            .where(SurplusRecord.batch_id == batch.id)
            .order_by(SurplusRecord.assessed_at.desc())
            .limit(1)
        )
        if latest_surplus is not None:
            latest_surplus.sold_quantity = round_quantity(latest_surplus.sold_quantity + item.quantity)

        inventory_updates.append(
            {
                "product_id": product.id,
                "batch_id": batch.id,
                "available_quantity": str(inv.available_quantity),
                "batch_remaining": str(batch.remaining_quantity),
            }
        )

    record_audit_log(
        db,
        actor_id=cashier_id,
        action="SALE_CREATED",
        entity_type="SALE",
        entity_id=sale.id,
        details={
            "sale_number": sale.sale_number,
            "total_amount": str(sale.total_amount),
            "total_items": str(sale.total_items),
        },
        ip_address=ip_address,
    )
    db.commit()

    # Reload with items
    loaded_sale = db.scalar(
        select(Sale).options(joinedload(Sale.items)).where(Sale.id == sale.id)
    )

    ws_manager.broadcast_sync(
        event_type="sale.recorded",
        data={
            "sale_id": sale.id,
            "sale_number": sale.sale_number,
            "total_amount": str(sale.total_amount),
            "markdown_revenue": str(sale.markdown_revenue),
            "inventory_updates": inventory_updates,
        },
        channel="sales",
    )
    return loaded_sale or sale


def get_product_sales_report(db: Session, days: int = 30) -> List[ProductSalesReportItem]:
    """Aggregate real stored sales grouped by product."""
    from datetime import timedelta

    since = utc_now() - timedelta(days=days)
    rows = db.execute(
        select(
            Product.id,
            Product.name,
            Product.sku,
            func.coalesce(func.sum(SaleItem.quantity), 0).label("units_sold"),
            func.coalesce(func.sum(SaleItem.original_unit_price * SaleItem.quantity), 0).label("gross_rev"),
            func.coalesce(func.sum(SaleItem.line_total), 0).label("net_rev"),
            func.coalesce(
                func.sum(
                    case((SaleItem.is_markdown.is_(True), SaleItem.line_total), else_=0)
                ),
                0,
            ).label("markdown_rev"),
            func.count(func.distinct(SaleItem.sale_id)).label("tx_count"),
        )
        .join(SaleItem, SaleItem.product_id == Product.id)
        .join(Sale, Sale.id == SaleItem.sale_id)
        .where(Sale.sold_at >= since)
        .group_by(Product.id, Product.name, Product.sku)
        .order_by(func.sum(SaleItem.line_total).desc())
    ).all()

    report: List[ProductSalesReportItem] = []
    for row in rows:
        gross = round_money(row.gross_rev)
        net = round_money(row.net_rev)
        report.append(
            ProductSalesReportItem(
                product_id=row.id,
                product_name=row.name,
                sku=row.sku,
                units_sold=round_quantity(row.units_sold),
                gross_revenue=gross,
                net_revenue=net,
                markdown_revenue=round_money(row.markdown_rev),
                discount_total=max(Decimal("0.00"), round_money(gross - net)),
                transactions_count=int(row.tx_count),
            )
        )
    return report


def get_sales_time_summary(db: Session, granularity: str = "daily", days: int = 14) -> List[SalesSummaryBucket]:
    """Return hourly or daily sales summaries derived strictly from stored transactions."""
    from datetime import timedelta

    import pandas as pd

    since = utc_now() - timedelta(days=days)
    rows = db.execute(
        select(
            Sale.sold_at,
            Sale.total_items,
            Sale.gross_amount,
            Sale.total_amount,
            Sale.markdown_revenue,
        ).where(Sale.sold_at >= since)
    ).all()

    if not rows:
        return []

    df = pd.DataFrame(
        [
            {
                "sold_at": r.sold_at,
                "units": float(r.total_items),
                "gross": float(r.gross_amount),
                "net": float(r.total_amount),
                "markdown": float(r.markdown_revenue),
            }
            for r in rows
        ]
    )
    df["sold_at"] = pd.to_datetime(df["sold_at"], utc=True)
    if granularity == "hourly":
        df["bucket"] = df["sold_at"].dt.strftime("%Y-%m-%d %H:00")
    else:
        df["bucket"] = df["sold_at"].dt.strftime("%Y-%m-%d")

    grouped = (
        df.groupby("bucket", as_index=False)
        .agg(
            transactions_count=("net", "count"),
            units_sold=("units", "sum"),
            gross_revenue=("gross", "sum"),
            net_revenue=("net", "sum"),
            markdown_revenue=("markdown", "sum"),
        )
        .sort_values("bucket")
    )

    return [
        SalesSummaryBucket(
            bucket=str(rec["bucket"]),
            transactions_count=int(rec["transactions_count"]),
            units_sold=round_quantity(rec["units_sold"]),
            gross_revenue=round_money(rec["gross_revenue"]),
            net_revenue=round_money(rec["net_revenue"]),
            markdown_revenue=round_money(rec["markdown_revenue"]),
        )
        for rec in grouped.to_dict(orient="records")
    ]
