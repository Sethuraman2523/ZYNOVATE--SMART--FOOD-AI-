"""Batch management, expiry detection, safety verification, and discard routes."""

import math
from datetime import timedelta
from decimal import Decimal
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.permissions import (
    get_client_ip,
    require_manager_or_admin,
    require_store_staff,
)
from app.database.connection import get_db
from app.models.batch import Batch, BatchStatus
from app.models.inventory import InventoryMovement, InventoryMovementType
from app.models.surplus import SurplusRecord, SurplusStatus
from app.models.user import User
from app.schemas.batch import (
    BatchCreate,
    BatchDiscardRequest,
    BatchRead,
    BatchSafetyAction,
    BatchUpdate,
    SafetyEvaluationResult,
)
from app.schemas.common import PaginatedResponse
from app.services.audit_service import record_audit_log
from app.services.inventory_service import create_batch, get_or_create_inventory, update_batch
from app.services.safety_service import SafetyService
from app.services.scheduler_service import run_expiry_and_cutoff_scan
from app.utils.datetime_utils import ensure_utc, utc_now
from app.utils.validators import round_quantity

router = APIRouter(prefix="/batches", tags=["Batches"])


def _to_batch_read(batch: Batch) -> BatchRead:
    return BatchRead(
        id=batch.id,
        batch_code=batch.batch_code,
        product_id=batch.product_id,
        product_name=batch.product.name if batch.product else None,
        sku=batch.product.sku if batch.product else None,
        initial_quantity=batch.initial_quantity,
        remaining_quantity=batch.remaining_quantity,
        unit_cost=batch.unit_cost,
        original_price=batch.original_price,
        current_price=batch.current_price,
        manufactured_at=batch.manufactured_at,
        expires_at=batch.expires_at,
        safe_selling_cutoff_at=batch.safe_selling_cutoff_at,
        status=batch.status,
        is_safety_verified=batch.is_safety_verified,
        verified_by_id=batch.verified_by_id,
        verified_at=batch.verified_at,
        is_recalled=batch.is_recalled,
        is_unsafe=batch.is_unsafe,
        safety_notes=batch.safety_notes,
        storage_location=batch.storage_location,
        markdown_started_at=batch.markdown_started_at,
        created_at=batch.created_at,
        updated_at=batch.updated_at,
    )


@router.post("", response_model=BatchRead, status_code=status.HTTP_201_CREATED)
def add_batch(
    payload: BatchCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_staff),
) -> BatchRead:
    batch = create_batch(db, payload, current_user.id, ip_address=get_client_ip(request))
    loaded = db.scalar(select(Batch).options(joinedload(Batch.product)).where(Batch.id == batch.id))
    return _to_batch_read(loaded)


@router.get("", response_model=PaginatedResponse[BatchRead])
def list_batches(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    product_id: int | None = Query(default=None, gt=0),
    status_filter: str | None = Query(default=None, alias="status"),
    is_safety_verified: bool | None = Query(default=None),
    sort_by: str = Query(default="expires_at", pattern="^(expires_at|remaining_quantity|created_at)$"),
    sort_order: str = Query(default="asc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> PaginatedResponse[BatchRead]:
    stmt = select(Batch).options(joinedload(Batch.product))
    count_stmt = select(func.count(Batch.id))

    if product_id is not None:
        stmt = stmt.where(Batch.product_id == product_id)
        count_stmt = count_stmt.where(Batch.product_id == product_id)
    if status_filter:
        stmt = stmt.where(Batch.status == status_filter.upper())
        count_stmt = count_stmt.where(Batch.status == status_filter.upper())
    if is_safety_verified is not None:
        stmt = stmt.where(Batch.is_safety_verified == is_safety_verified)
        count_stmt = count_stmt.where(Batch.is_safety_verified == is_safety_verified)

    sort_col = getattr(Batch, sort_by)
    order_clause = sort_col.desc() if sort_order == "desc" else sort_col.asc()

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(order_clause).offset((page - 1) * page_size).limit(page_size)
    ).all()

    return PaginatedResponse(
        items=[_to_batch_read(b) for b in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/near-expiry", response_model=List[BatchRead])
def get_near_expiry_batches(
    hours: int = Query(default=settings.NEAR_EXPIRY_WINDOW_HOURS, ge=1, le=720),
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> List[BatchRead]:
    now = utc_now()
    horizon = now + timedelta(hours=hours)
    rows = db.scalars(
        select(Batch)
        .options(joinedload(Batch.product))
        .where(
            Batch.remaining_quantity > 0,
            Batch.expires_at > now,
            Batch.expires_at <= horizon,
        )
        .order_by(Batch.expires_at.asc())
    ).all()
    return [_to_batch_read(b) for b in rows]


@router.get("/expired", response_model=List[BatchRead])
def get_expired_batches(
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> List[BatchRead]:
    now = utc_now()
    rows = db.scalars(
        select(Batch)
        .options(joinedload(Batch.product))
        .where((Batch.expires_at <= now) | (Batch.status == BatchStatus.EXPIRED.value))
        .order_by(Batch.expires_at.asc())
    ).all()
    return [_to_batch_read(b) for b in rows]


@router.post("/run-expiry-scan", summary="Trigger an immediate expiry and cutoff scan")
def trigger_expiry_scan(
    db: Session = Depends(get_db),
    _: User = Depends(require_manager_or_admin),
) -> dict:
    return run_expiry_and_cutoff_scan(db)


@router.get("/{batch_id}", response_model=BatchRead)
def get_batch(
    batch_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> BatchRead:
    batch = db.scalar(select(Batch).options(joinedload(Batch.product)).where(Batch.id == batch_id))
    if batch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found.")
    return _to_batch_read(batch)


@router.patch("/{batch_id}", response_model=BatchRead)
def patch_batch(
    batch_id: int,
    payload: BatchUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin),
) -> BatchRead:
    batch = db.scalar(select(Batch).options(joinedload(Batch.product)).where(Batch.id == batch_id))
    if batch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found.")
    updated = update_batch(db, batch, payload, current_user.id)
    loaded = db.scalar(select(Batch).options(joinedload(Batch.product)).where(Batch.id == updated.id))
    return _to_batch_read(loaded)


@router.get("/{batch_id}/safety", response_model=SafetyEvaluationResult)
def evaluate_batch_safety(
    batch_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> SafetyEvaluationResult:
    batch = db.scalar(select(Batch).options(joinedload(Batch.product)).where(Batch.id == batch_id))
    if batch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found.")
    return SafetyService.evaluate_batch(batch, batch.product)


@router.post("/{batch_id}/verify", response_model=BatchRead)
def verify_batch_safety(
    batch_id: int,
    payload: BatchSafetyAction,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_staff),
) -> BatchRead:
    batch = db.scalar(select(Batch).options(joinedload(Batch.product)).where(Batch.id == batch_id))
    if batch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found.")
    if batch.is_recalled or batch.is_unsafe or batch.status == BatchStatus.EXPIRED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot verify a recalled, unsafe, or expired batch.",
        )
    batch.is_safety_verified = True
    batch.verified_by_id = current_user.id
    batch.verified_at = utc_now()
    if payload.notes:
        batch.safety_notes = payload.notes
    record_audit_log(
        db,
        actor_id=current_user.id,
        action="BATCH_SAFETY_VERIFIED",
        entity_type="BATCH",
        entity_id=batch.id,
        details={"notes": payload.notes},
    )
    db.commit()
    db.refresh(batch)
    return _to_batch_read(batch)


@router.post("/{batch_id}/mark-unsafe", response_model=BatchRead)
def mark_batch_unsafe(
    batch_id: int,
    payload: BatchSafetyAction,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_staff),
) -> BatchRead:
    batch = db.scalar(select(Batch).options(joinedload(Batch.product)).where(Batch.id == batch_id))
    if batch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found.")
    batch.is_unsafe = True
    batch.is_safety_verified = False
    batch.status = BatchStatus.UNSAFE.value
    batch.safety_notes = payload.notes or "Flagged unsafe by staff."
    record_audit_log(
        db,
        actor_id=current_user.id,
        action="BATCH_MARKED_UNSAFE",
        entity_type="BATCH",
        entity_id=batch.id,
        details={"notes": batch.safety_notes},
    )
    db.commit()
    db.refresh(batch)
    return _to_batch_read(batch)


@router.post("/{batch_id}/recall", response_model=BatchRead)
def recall_batch(
    batch_id: int,
    payload: BatchSafetyAction,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin),
) -> BatchRead:
    batch = db.scalar(select(Batch).options(joinedload(Batch.product)).where(Batch.id == batch_id))
    if batch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found.")
    batch.is_recalled = True
    batch.is_safety_verified = False
    batch.status = BatchStatus.RECALLED.value
    batch.safety_notes = payload.notes or "Batch recalled."
    record_audit_log(
        db,
        actor_id=current_user.id,
        action="BATCH_RECALLED",
        entity_type="BATCH",
        entity_id=batch.id,
        details={"notes": batch.safety_notes},
    )
    db.commit()
    db.refresh(batch)
    return _to_batch_read(batch)


@router.post("/{batch_id}/discard", response_model=BatchRead)
def discard_batch_stock(
    batch_id: int,
    payload: BatchDiscardRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_staff),
) -> BatchRead:
    batch = db.scalar(
        select(Batch)
        .options(joinedload(Batch.product))
        .where(Batch.id == batch_id)
        .with_for_update(of=Batch)
    )
    if batch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found.")

    qty = round_quantity(payload.quantity) if payload.quantity is not None else batch.remaining_quantity
    if qty <= Decimal("0") or qty > batch.remaining_quantity:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Discard quantity must be positive and cannot exceed remaining stock.",
        )

    batch.remaining_quantity = round_quantity(batch.remaining_quantity - qty)
    if batch.remaining_quantity == Decimal("0"):
        batch.status = (
            BatchStatus.EXPIRED.value
            if utc_now() >= ensure_utc(batch.expires_at)
            else BatchStatus.DEPLETED.value
        )

    # Atomically update latest SurplusRecord inside the same transaction with row locking
    latest_surplus = db.scalar(
        select(SurplusRecord)
        .where(SurplusRecord.batch_id == batch.id)
        .order_by(SurplusRecord.assessed_at.desc(), SurplusRecord.id.desc())
        .limit(1)
        .with_for_update()
    )
    if latest_surplus is not None:
        latest_surplus.discarded_quantity = round_quantity(latest_surplus.discarded_quantity + qty)
        if batch.remaining_quantity == Decimal("0"):
            latest_surplus.status = SurplusStatus.DISCARDED.value
            latest_surplus.donation_eligible = False
        elif latest_surplus.status in {
            SurplusStatus.IDENTIFIED.value,
            SurplusStatus.MARKDOWN_ACTIVE.value,
            SurplusStatus.DONATION_ELIGIBLE.value,
        }:
            latest_surplus.status = SurplusStatus.PARTIALLY_CLEARED.value

    inv = get_or_create_inventory(db, batch.product, lock=True)
    inv.total_quantity = max(Decimal("0.000"), round_quantity(inv.total_quantity - qty))
    inv.available_quantity = max(Decimal("0.000"), round_quantity(inv.available_quantity - qty))

    db.add(
        InventoryMovement(
            product_id=batch.product_id,
            batch_id=batch.id,
            movement_type=InventoryMovementType.EXPIRED_DISCARD.value,
            quantity_delta=-qty,
            balance_after=inv.available_quantity,
            reference_type="DISCARD",
            reference_id=batch.id,
            notes=payload.reason,
            performed_by_id=current_user.id,
        )
    )
    record_audit_log(
        db,
        actor_id=current_user.id,
        action="BATCH_DISCARDED",
        entity_type="BATCH",
        entity_id=batch.id,
        details={"quantity": str(qty), "reason": payload.reason},
    )
    db.commit()
    db.refresh(batch)
    return _to_batch_read(batch)
