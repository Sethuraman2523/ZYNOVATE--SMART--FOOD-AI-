"""Inventory viewing, threshold management, stock adjustments, and movement ledger routes."""

import math
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.permissions import (
    get_client_ip,
    require_manager_or_admin,
    require_store_staff,
)
from app.database.connection import get_db
from app.models.inventory import Inventory, InventoryMovement
from app.models.product import Product
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.inventory import (
    InventoryMovementRead,
    InventoryRead,
    InventoryThresholdUpdate,
    StockAdjustmentRequest,
)
from app.services.inventory_service import adjust_stock, list_low_stock_inventory
from app.utils.validators import round_quantity

router = APIRouter(prefix="/inventory", tags=["Inventory"])


def _to_inventory_read(inv: Inventory) -> InventoryRead:
    return InventoryRead(
        id=inv.id,
        product_id=inv.product_id,
        product_name=inv.product.name if inv.product else None,
        sku=inv.product.sku if inv.product else None,
        unit=inv.product.unit if inv.product else None,
        total_quantity=inv.total_quantity,
        available_quantity=inv.available_quantity,
        reserved_quantity=inv.reserved_quantity,
        low_stock_threshold=inv.low_stock_threshold,
        is_low_stock=inv.available_quantity <= inv.low_stock_threshold,
        updated_at=inv.updated_at,
    )


@router.get("", response_model=PaginatedResponse[InventoryRead])
def list_inventory(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    product_id: int | None = Query(default=None, gt=0),
    is_low_stock: bool | None = Query(default=None),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> PaginatedResponse[InventoryRead]:
    stmt = select(Inventory).options(joinedload(Inventory.product))
    count_stmt = select(func.count(Inventory.id))

    if product_id is not None:
        stmt = stmt.where(Inventory.product_id == product_id)
        count_stmt = count_stmt.where(Inventory.product_id == product_id)
    if is_low_stock is True:
        stmt = stmt.where(Inventory.available_quantity <= Inventory.low_stock_threshold)
        count_stmt = count_stmt.where(Inventory.available_quantity <= Inventory.low_stock_threshold)
    elif is_low_stock is False:
        stmt = stmt.where(Inventory.available_quantity > Inventory.low_stock_threshold)
        count_stmt = count_stmt.where(Inventory.available_quantity > Inventory.low_stock_threshold)
    if search:
        term = f"%{search.strip()}%"
        cond = or_(Product.name.ilike(term), Product.sku.ilike(term))
        stmt = stmt.join(Product, Inventory.product_id == Product.id).where(cond)
        count_stmt = count_stmt.join(Product, Inventory.product_id == Product.id).where(cond)

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(Inventory.product_id.asc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    return PaginatedResponse(
        items=[_to_inventory_read(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/low-stock", response_model=List[InventoryRead])
def get_low_stock(
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> List[InventoryRead]:
    return [_to_inventory_read(r) for r in list_low_stock_inventory(db)]


@router.get("/movements", response_model=PaginatedResponse[InventoryMovementRead])
def list_movements(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    product_id: int | None = Query(default=None, gt=0),
    batch_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> PaginatedResponse[InventoryMovementRead]:
    stmt = select(InventoryMovement)
    count_stmt = select(func.count(InventoryMovement.id))

    if product_id is not None:
        stmt = stmt.where(InventoryMovement.product_id == product_id)
        count_stmt = count_stmt.where(InventoryMovement.product_id == product_id)
    if batch_id is not None:
        stmt = stmt.where(InventoryMovement.batch_id == batch_id)
        count_stmt = count_stmt.where(InventoryMovement.batch_id == batch_id)

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(InventoryMovement.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse(
        items=[InventoryMovementRead.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.post("/adjust", response_model=InventoryMovementRead, status_code=status.HTTP_201_CREATED)
def adjust_inventory(
    payload: StockAdjustmentRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_staff),
) -> InventoryMovementRead:
    movement = adjust_stock(db, payload, current_user.id, ip_address=get_client_ip(request))
    return InventoryMovementRead.model_validate(movement)


@router.patch("/{product_id}/threshold", response_model=InventoryRead)
def update_low_stock_threshold(
    product_id: int,
    payload: InventoryThresholdUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager_or_admin),
) -> InventoryRead:
    inv = db.scalar(
        select(Inventory).options(joinedload(Inventory.product)).where(Inventory.product_id == product_id)
    )
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory record not found.")
    inv.low_stock_threshold = round_quantity(payload.low_stock_threshold)
    db.commit()
    db.refresh(inv)
    return _to_inventory_read(inv)
