"""Donation lifecycle workflow routes."""

import math
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import (
    assert_partner_owns_record,
    get_client_ip,
    get_partner_for_user,
    require_donation_access,
    require_store_staff,
)
from app.database.connection import get_db
from app.models.batch import Batch
from app.models.donation import Donation, DonationStatus
from app.models.partner import DonationPartner
from app.models.product import Product
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.donation import (
    DonationCreate,
    DonationHandoverPayload,
    DonationRead,
    DonationReasonPayload,
    DonationRequestPartnerPayload,
    DonationSchedulePayload,
)
from app.services.donation_service import DonationService

router = APIRouter(prefix="/donations", tags=["Donations"])


def _bulk_to_donation_reads(db: Session, rows: List[Donation]) -> List[DonationRead]:
    """Serialize donations using bulk IN queries to avoid N+1 database round-trips."""
    if not rows:
        return []
    product_ids = {d.product_id for d in rows}
    batch_ids = {d.batch_id for d in rows}
    partner_ids = {d.partner_id for d in rows if d.partner_id is not None}

    products = {
        p.id: p.name
        for p in db.scalars(select(Product).where(Product.id.in_(product_ids))).all()
    }
    batches = {
        b.id: b.batch_code
        for b in db.scalars(select(Batch).where(Batch.id.in_(batch_ids))).all()
    }
    partners = (
        {
            pt.id: pt.organization_name
            for pt in db.scalars(
                select(DonationPartner).where(DonationPartner.id.in_(partner_ids))
            ).all()
        }
        if partner_ids
        else {}
    )
    return [
        DonationRead(
            id=d.id,
            donation_code=d.donation_code,
            surplus_record_id=d.surplus_record_id,
            product_id=d.product_id,
            product_name=products.get(d.product_id),
            batch_id=d.batch_id,
            batch_code=batches.get(d.batch_id),
            partner_id=d.partner_id,
            partner_name=partners.get(d.partner_id) if d.partner_id else None,
            quantity=d.quantity,
            status=d.status,
            scheduled_pickup_at=d.scheduled_pickup_at,
            requested_at=d.requested_at,
            accepted_at=d.accepted_at,
            rejected_at=d.rejected_at,
            rejection_reason=d.rejection_reason,
            collected_at=d.collected_at,
            handed_over_at=d.handed_over_at,
            cancelled_at=d.cancelled_at,
            cancellation_reason=d.cancellation_reason,
            staff_verified_by_id=d.staff_verified_by_id,
            handover_notes=d.handover_notes,
            created_by_id=d.created_by_id,
            created_at=d.created_at,
            updated_at=d.updated_at,
        )
        for d in rows
    ]


def _to_donation_read(db: Session, d: Donation) -> DonationRead:
    return _bulk_to_donation_reads(db, [d])[0]


@router.post("", response_model=DonationRead, status_code=status.HTTP_201_CREATED)
def create_donation(
    payload: DonationCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_staff),
) -> DonationRead:
    service = DonationService()
    donation = service.create_donation(
        db,
        batch_id=payload.batch_id,
        quantity=payload.quantity,
        partner_id=payload.partner_id,
        surplus_record_id=payload.surplus_record_id,
        scheduled_pickup_at=payload.scheduled_pickup_at,
        handover_notes=payload.handover_notes,
        actor_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    return _to_donation_read(db, donation)


@router.get("/available", response_model=List[DonationRead])
def list_available_donations(
    db: Session = Depends(get_db),
    _: User = Depends(require_donation_access),
) -> List[DonationRead]:
    rows = db.scalars(
        select(Donation)
        .where(Donation.status == DonationStatus.AVAILABLE.value)
        .order_by(Donation.created_at.desc())
    ).all()
    return _bulk_to_donation_reads(db, list(rows))


@router.get("", response_model=PaginatedResponse[DonationRead])
def list_donations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    partner_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_donation_access),
) -> PaginatedResponse[DonationRead]:
    stmt = select(Donation)
    count_stmt = select(func.count(Donation.id))

    if current_user.role.name == "DONATION_PARTNER":
        own_partner = get_partner_for_user(db, current_user)
        if partner_id is not None and (own_partner is None or partner_id != own_partner.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to view another partner's donations.",
            )
        if own_partner is not None:
            cond = (Donation.partner_id == own_partner.id) | (
                Donation.status == DonationStatus.AVAILABLE.value
            )
        else:
            cond = Donation.status == DonationStatus.AVAILABLE.value
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    elif partner_id is not None:
        stmt = stmt.where(Donation.partner_id == partner_id)
        count_stmt = count_stmt.where(Donation.partner_id == partner_id)

    if status_filter:
        stmt = stmt.where(Donation.status == status_filter.upper())
        count_stmt = count_stmt.where(Donation.status == status_filter.upper())

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(Donation.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    return PaginatedResponse(
        items=_bulk_to_donation_reads(db, list(rows)),
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/{donation_id}", response_model=DonationRead)
def get_donation(
    donation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_donation_access),
) -> DonationRead:
    d = db.get(Donation, donation_id)
    if d is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")
    if d.status != DonationStatus.AVAILABLE.value:
        assert_partner_owns_record(db, current_user, d.partner_id)
    return _to_donation_read(db, d)


@router.post("/{donation_id}/request", response_model=DonationRead)
def request_donation_partner(
    donation_id: int,
    payload: DonationRequestPartnerPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_staff),
) -> DonationRead:
    d = DonationService().request_partner(
        db, donation_id, payload.partner_id, payload.scheduled_pickup_at, current_user.id
    )
    return _to_donation_read(db, d)


@router.post("/{donation_id}/accept", response_model=DonationRead)
def accept_donation(
    donation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_donation_access),
) -> DonationRead:
    existing = db.get(Donation, donation_id)
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")
    assert_partner_owns_record(db, current_user, existing.partner_id)
    d = DonationService().accept(db, donation_id, current_user.id)
    return _to_donation_read(db, d)


@router.post("/{donation_id}/reject", response_model=DonationRead)
def reject_donation(
    donation_id: int,
    payload: DonationReasonPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_donation_access),
) -> DonationRead:
    existing = db.get(Donation, donation_id)
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")
    assert_partner_owns_record(db, current_user, existing.partner_id)
    d = DonationService().reject(db, donation_id, payload.reason, current_user.id)
    return _to_donation_read(db, d)


@router.post("/{donation_id}/schedule", response_model=DonationRead)
def schedule_donation_pickup(
    donation_id: int,
    payload: DonationSchedulePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_donation_access),
) -> DonationRead:
    existing = db.get(Donation, donation_id)
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")
    assert_partner_owns_record(db, current_user, existing.partner_id)
    d = DonationService().schedule_pickup(db, donation_id, payload.scheduled_pickup_at, current_user.id)
    return _to_donation_read(db, d)


@router.post("/{donation_id}/collect", response_model=DonationRead)
def collect_donation(
    donation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_donation_access),
) -> DonationRead:
    existing = db.get(Donation, donation_id)
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")
    assert_partner_owns_record(db, current_user, existing.partner_id)
    d = DonationService().mark_collected(db, donation_id, current_user.id)
    return _to_donation_read(db, d)


@router.post("/{donation_id}/handover", response_model=DonationRead)
def handover_donation(
    donation_id: int,
    payload: DonationHandoverPayload,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_staff),
) -> DonationRead:
    d = DonationService().confirm_handover(
        db,
        donation_id,
        payload.handover_notes,
        current_user.id,
        ip_address=get_client_ip(request),
    )
    return _to_donation_read(db, d)


@router.post("/{donation_id}/cancel", response_model=DonationRead)
def cancel_donation(
    donation_id: int,
    payload: DonationReasonPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_staff),
) -> DonationRead:
    d = DonationService().cancel(db, donation_id, payload.reason, current_user.id)
    return _to_donation_read(db, d)
