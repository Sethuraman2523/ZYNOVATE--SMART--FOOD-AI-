"""Surplus identification and eligibility routes."""

import math
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import require_donation_access, require_store_staff
from app.database.connection import get_db
from app.models.batch import Batch
from app.models.product import Product
from app.models.surplus import SurplusRecord
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.surplus import SurplusAssessRequest, SurplusRead
from app.services.surplus_service import run_surplus_assessment

router = APIRouter(prefix="/surplus", tags=["Surplus"])


def _bulk_to_surplus_reads(db: Session, rows: List[SurplusRecord]) -> List[SurplusRead]:
    """Serialize surplus records using bulk IN queries to avoid N+1 round-trips."""
    if not rows:
        return []
    product_ids = {r.product_id for r in rows}
    batch_ids = {r.batch_id for r in rows}
    products = {
        p.id: p.name
        for p in db.scalars(select(Product).where(Product.id.in_(product_ids))).all()
    }
    batches = {
        b.id: b.batch_code
        for b in db.scalars(select(Batch).where(Batch.id.in_(batch_ids))).all()
    }
    return [
        SurplusRead(
            id=record.id,
            product_id=record.product_id,
            product_name=products.get(record.product_id),
            batch_id=record.batch_id,
            batch_code=batches.get(record.batch_id),
            prediction_id=record.prediction_id,
            recorded_quantity=record.recorded_quantity,
            predicted_demand=record.predicted_demand,
            expected_surplus=record.expected_surplus,
            sold_quantity=record.sold_quantity,
            donated_quantity=record.donated_quantity,
            discarded_quantity=record.discarded_quantity,
            remaining_safe_hours=record.remaining_safe_hours,
            donation_eligible=record.donation_eligible,
            ineligibility_reason=record.ineligibility_reason,
            status=record.status,
            assessed_at=record.assessed_at,
            assessed_by_id=record.assessed_by_id,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )
        for record in rows
    ]


def _to_surplus_read(db: Session, record: SurplusRecord) -> SurplusRead:
    return _bulk_to_surplus_reads(db, [record])[0]


@router.post("/assess", response_model=List[SurplusRead], status_code=status.HTTP_201_CREATED)
def assess_surplus(
    payload: SurplusAssessRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_staff),
) -> List[SurplusRead]:
    records = run_surplus_assessment(db, batch_id=payload.batch_id, actor_id=current_user.id)
    return _bulk_to_surplus_reads(db, list(records))


@router.get("/eligible", response_model=List[SurplusRead])
def list_eligible_surplus(
    db: Session = Depends(get_db),
    _: User = Depends(require_donation_access),
) -> List[SurplusRead]:
    rows = db.scalars(
        select(SurplusRecord)
        .where(SurplusRecord.donation_eligible.is_(True))
        .order_by(SurplusRecord.remaining_safe_hours.asc())
    ).all()
    return _bulk_to_surplus_reads(db, list(rows))


@router.get("", response_model=PaginatedResponse[SurplusRead])
def list_surplus(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    donation_eligible: bool | None = Query(default=None),
    batch_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> PaginatedResponse[SurplusRead]:
    stmt = select(SurplusRecord)
    count_stmt = select(func.count(SurplusRecord.id))

    if donation_eligible is not None:
        stmt = stmt.where(SurplusRecord.donation_eligible == donation_eligible)
        count_stmt = count_stmt.where(SurplusRecord.donation_eligible == donation_eligible)
    if batch_id is not None:
        stmt = stmt.where(SurplusRecord.batch_id == batch_id)
        count_stmt = count_stmt.where(SurplusRecord.batch_id == batch_id)

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(SurplusRecord.assessed_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse(
        items=_bulk_to_surplus_reads(db, list(rows)),
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/{surplus_id}", response_model=SurplusRead)
def get_surplus(
    surplus_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> SurplusRead:
    rec = db.get(SurplusRecord, surplus_id)
    if rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Surplus record not found.")
    return _to_surplus_read(db, rec)
