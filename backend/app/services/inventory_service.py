"""Inventory and Batch management service with transactional consistency."""

from datetime import timedelta
from decimal import Decimal
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models.batch import Batch, BatchStatus
from app.models.inventory import Inventory, InventoryMovement, InventoryMovementType
from app.models.product import Product
from app.schemas.batch import BatchCreate, BatchUpdate
from app.schemas.inventory import StockAdjustmentRequest
from app.services.audit_service import record_audit_log
from app.utils.datetime_utils import ensure_utc, utc_now
from app.utils.validators import round_money, round_quantity
from app.websocket.manager import ws_manager


def get_or_create_inventory(db: Session, product: Product, lock: bool = False) -> Inventory:
    """Fetch product Inventory summary row, optionally locking it FOR UPDATE."""
    stmt = select(Inventory).where(Inventory.product_id == product.id)
    if lock:
        stmt = stmt.with_for_update()
    inv = db.scalar(stmt)
    if inv is None:
        inv = Inventory(
            product_id=product.id,
            total_quantity=Decimal("0.000"),
            available_quantity=Decimal("0.000"),
            reserved_quantity=Decimal("0.000"),
            low_stock_threshold=product.low_stock_threshold,
        )
        db.add(inv)
        db.flush()
    return inv


def sync_inventory_from_batches(db: Session, product: Product, lock: bool = True) -> Inventory:
    """Recompute inventory total/available stock from active sellable batches safely."""
    inv = get_or_create_inventory(db, product, lock=lock)
    total = db.scalar(
        select(func.coalesce(func.sum(Batch.remaining_quantity), 0)).where(
            Batch.product_id == product.id
        )
    ) or Decimal("0.000")
    total_qty = round_quantity(total)
    inv.total_quantity = total_qty
    inv.available_quantity = max(Decimal("0.000"), round_quantity(total_qty - inv.reserved_quantity))
    return inv


def create_batch(
    db: Session,
    payload: BatchCreate,
    actor_id: int,
    ip_address: Optional[str] = None,
) -> Batch:
    """Create a new stock batch and transactionally update inventory + movement ledger."""
    product = db.get(Product, payload.product_id)
    if product is None or not product.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active product not found.",
        )

    existing = db.scalar(select(Batch.id).where(Batch.batch_code == payload.batch_code.strip().upper()))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A batch with this batch_code already exists.",
        )

    expires_at = ensure_utc(payload.expires_at)
    cutoff_minutes = product.default_safe_cutoff_minutes or settings.DEFAULT_SAFE_CUTOFF_MINUTES
    cutoff_at = (
        ensure_utc(payload.safe_selling_cutoff_at)
        if payload.safe_selling_cutoff_at
        else expires_at - timedelta(minutes=cutoff_minutes)
    )
    if cutoff_at > expires_at:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="safe_selling_cutoff_at must not be later than expires_at.",
        )

    now = utc_now()
    if now >= expires_at:
        initial_status = BatchStatus.EXPIRED.value
    elif now >= cutoff_at:
        initial_status = BatchStatus.CUTOFF_REACHED.value
    elif (expires_at - now).total_seconds() / 3600.0 <= settings.NEAR_EXPIRY_WINDOW_HOURS:
        initial_status = BatchStatus.NEAR_EXPIRY.value
    else:
        initial_status = BatchStatus.ACTIVE.value

    orig_price = round_money(payload.original_price or product.original_price)
    qty = round_quantity(payload.initial_quantity)

    batch = Batch(
        batch_code=payload.batch_code.strip().upper(),
        product_id=product.id,
        initial_quantity=qty,
        remaining_quantity=qty,
        unit_cost=round_money(payload.unit_cost) if payload.unit_cost is not None else None,
        original_price=orig_price,
        current_price=orig_price,
        manufactured_at=ensure_utc(payload.manufactured_at) if payload.manufactured_at else None,
        expires_at=expires_at,
        safe_selling_cutoff_at=cutoff_at,
        status=initial_status,
        is_safety_verified=payload.is_safety_verified,
        verified_by_id=actor_id if payload.is_safety_verified else None,
        verified_at=now if payload.is_safety_verified else None,
        safety_notes=payload.safety_notes,
        storage_location=payload.storage_location,
    )
    db.add(batch)
    db.flush()

    inv = get_or_create_inventory(db, product, lock=True)
    inv.total_quantity = round_quantity(inv.total_quantity + qty)
    inv.available_quantity = round_quantity(inv.available_quantity + qty)

    movement = InventoryMovement(
        product_id=product.id,
        batch_id=batch.id,
        movement_type=InventoryMovementType.STOCK_IN.value,
        quantity_delta=qty,
        balance_after=inv.available_quantity,
        reference_type="BATCH",
        reference_id=batch.id,
        notes=f"Initial stock added for batch {batch.batch_code}",
        performed_by_id=actor_id,
    )
    db.add(movement)
    record_audit_log(
        db,
        actor_id=actor_id,
        action="BATCH_CREATED",
        entity_type="BATCH",
        entity_id=batch.id,
        details={"batch_code": batch.batch_code, "product_id": product.id, "quantity": str(qty)},
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(batch)

    ws_manager.broadcast_sync(
        event_type="inventory.updated",
        data={
            "product_id": product.id,
            "batch_id": batch.id,
            "batch_code": batch.batch_code,
            "available_quantity": str(inv.available_quantity),
            "change": str(qty),
            "reason": "BATCH_CREATED",
        },
        channel="inventory",
    )
    return batch


def update_batch(
    db: Session,
    batch: Batch,
    payload: BatchUpdate,
    actor_id: int,
) -> Batch:
    """Update mutable batch metadata while preserving cutoff <= expiry invariant."""
    new_expires = ensure_utc(payload.expires_at) if payload.expires_at else ensure_utc(batch.expires_at)
    new_cutoff = (
        ensure_utc(payload.safe_selling_cutoff_at)
        if payload.safe_selling_cutoff_at
        else ensure_utc(batch.safe_selling_cutoff_at)
    )
    if new_cutoff > new_expires:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="safe_selling_cutoff_at cannot be later than expires_at.",
        )

    if payload.expires_at is not None:
        batch.expires_at = new_expires
    if payload.safe_selling_cutoff_at is not None:
        batch.safe_selling_cutoff_at = new_cutoff
    if payload.unit_cost is not None:
        batch.unit_cost = round_money(payload.unit_cost)
    if payload.storage_location is not None:
        batch.storage_location = payload.storage_location
    if payload.safety_notes is not None:
        batch.safety_notes = payload.safety_notes

    record_audit_log(
        db,
        actor_id=actor_id,
        action="BATCH_UPDATED",
        entity_type="BATCH",
        entity_id=batch.id,
        details=payload.model_dump(exclude_none=True, mode="json"),
    )
    db.commit()
    db.refresh(batch)
    return batch


def adjust_stock(
    db: Session,
    payload: StockAdjustmentRequest,
    actor_id: int,
    ip_address: Optional[str] = None,
) -> InventoryMovement:
    """Perform a transactional stock adjustment preventing negative stock."""
    product = db.get(Product, payload.product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

    inv = get_or_create_inventory(db, product, lock=True)
    delta = round_quantity(payload.quantity_delta)

    if payload.batch_id is not None:
        batch = db.scalar(
            select(Batch)
            .where(Batch.id == payload.batch_id, Batch.product_id == product.id)
            .with_for_update()
        )
        if batch is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Batch not found for specified product.",
            )
        new_remaining = round_quantity(batch.remaining_quantity + delta)
        if new_remaining < Decimal("0"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Stock adjustment would result in negative batch quantity.",
            )
        if new_remaining > batch.initial_quantity:
            batch.initial_quantity = new_remaining
        batch.remaining_quantity = new_remaining
        if new_remaining == Decimal("0") and batch.status not in {
            BatchStatus.EXPIRED.value,
            BatchStatus.RECALLED.value,
            BatchStatus.UNSAFE.value,
        }:
            batch.status = BatchStatus.DEPLETED.value

    new_total = round_quantity(inv.total_quantity + delta)
    new_available = round_quantity(inv.available_quantity + delta)
    if new_total < Decimal("0") or new_available < Decimal("0"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Stock adjustment would result in negative inventory.",
        )

    inv.total_quantity = new_total
    inv.available_quantity = new_available

    movement = InventoryMovement(
        product_id=product.id,
        batch_id=payload.batch_id,
        movement_type=payload.movement_type.value,
        quantity_delta=delta,
        balance_after=new_available,
        reference_type="MANUAL_ADJUSTMENT",
        notes=payload.notes,
        performed_by_id=actor_id,
    )
    db.add(movement)
    record_audit_log(
        db,
        actor_id=actor_id,
        action="INVENTORY_ADJUSTED",
        entity_type="INVENTORY",
        entity_id=inv.id,
        details={
            "product_id": product.id,
            "batch_id": payload.batch_id,
            "quantity_delta": str(delta),
            "balance_after": str(new_available),
        },
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(movement)

    ws_manager.broadcast_sync(
        event_type="inventory.updated",
        data={
            "product_id": product.id,
            "batch_id": payload.batch_id,
            "available_quantity": str(inv.available_quantity),
            "change": str(delta),
            "reason": payload.movement_type.value,
        },
        channel="inventory",
    )
    return movement


def list_low_stock_inventory(db: Session) -> List[Inventory]:
    """Return inventory rows at or below their configured low-stock threshold."""
    return list(
        db.scalars(
            select(Inventory)
            .options(joinedload(Inventory.product))
            .where(Inventory.available_quantity <= Inventory.low_stock_threshold)
            .order_by(Inventory.available_quantity.asc())
        ).all()
    )
