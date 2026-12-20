"""Donation partner registration, listing, updates, and verification routes."""

import math

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.permissions import (
    assert_partner_owns_record,
    require_donation_access,
    require_manager_or_admin,
    require_store_staff,
)
from app.database.connection import get_db
from app.models.partner import DonationPartner
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.donation import PartnerCreate, PartnerRead, PartnerUpdate
from app.services.audit_service import record_audit_log
from app.utils.datetime_utils import utc_now

router = APIRouter(prefix="/partners", tags=["Donation Partners"])


@router.post("", response_model=PartnerRead, status_code=status.HTTP_201_CREATED)
def register_partner(
    payload: PartnerCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_donation_access),
) -> PartnerRead:
    existing = db.scalar(
        select(DonationPartner.id).where(
            or_(
                DonationPartner.registration_number == payload.registration_number.strip(),
                DonationPartner.email == payload.email.lower().strip(),
            )
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A partner with this registration_number or email already exists.",
        )

    bound_user_id = payload.user_id
    if current_user.role.name == "DONATION_PARTNER":
        if payload.user_id is not None and payload.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Donation partners can only register an organization linked to their own account.",
            )
        bound_user_id = current_user.id

    partner = DonationPartner(
        organization_name=payload.organization_name.strip(),
        registration_number=payload.registration_number.strip(),
        contact_person=payload.contact_person.strip(),
        email=payload.email.lower().strip(),
        phone=payload.phone.strip(),
        address=payload.address.strip(),
        telegram_chat_id=payload.telegram_chat_id,
        notification_opt_in=payload.notification_opt_in,
        pickup_capacity_kg=payload.pickup_capacity_kg,
        user_id=bound_user_id,
        is_verified=False,
    )
    db.add(partner)
    db.flush()
    record_audit_log(
        db,
        actor_id=current_user.id,
        action="PARTNER_REGISTERED",
        entity_type="DONATION_PARTNER",
        entity_id=partner.id,
    )
    db.commit()
    db.refresh(partner)
    return PartnerRead.model_validate(partner)


@router.get("", response_model=PaginatedResponse[PartnerRead])
def list_partners(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    is_verified: bool | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> PaginatedResponse[PartnerRead]:
    stmt = select(DonationPartner)
    count_stmt = select(func.count(DonationPartner.id))
    if is_verified is not None:
        stmt = stmt.where(DonationPartner.is_verified == is_verified)
        count_stmt = count_stmt.where(DonationPartner.is_verified == is_verified)

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(DonationPartner.organization_name.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse(
        items=[PartnerRead.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/{partner_id}", response_model=PartnerRead)
def get_partner(
    partner_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_donation_access),
) -> PartnerRead:
    assert_partner_owns_record(db, current_user, partner_id)
    partner = db.get(DonationPartner, partner_id)
    if partner is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Partner not found.")
    return PartnerRead.model_validate(partner)


@router.patch("/{partner_id}", response_model=PartnerRead)
def update_partner(
    partner_id: int,
    payload: PartnerUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager_or_admin),
) -> PartnerRead:
    partner = db.get(DonationPartner, partner_id)
    if partner is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Partner not found.")
    for field, val in payload.model_dump(exclude_none=True).items():
        setattr(partner, field, val)
    db.commit()
    db.refresh(partner)
    return PartnerRead.model_validate(partner)


@router.post("/{partner_id}/verify", response_model=PartnerRead)
def verify_partner(
    partner_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin),
) -> PartnerRead:
    partner = db.get(DonationPartner, partner_id)
    if partner is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Partner not found.")
    partner.is_verified = True
    partner.verified_by_id = current_user.id
    partner.verified_at = utc_now()
    record_audit_log(
        db,
        actor_id=current_user.id,
        action="PARTNER_VERIFIED",
        entity_type="DONATION_PARTNER",
        entity_id=partner.id,
    )
    db.commit()
    db.refresh(partner)
    return PartnerRead.model_validate(partner)
