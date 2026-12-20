"""Donation workflow service with strict status transitions and food safety enforcement."""

import uuid
from typing import Dict, Optional, Set

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.batch import Batch, BatchStatus
from app.models.donation import Donation, DonationStatus
from app.models.inventory import InventoryMovement, InventoryMovementType
from app.models.notification import NotificationChannel, NotificationType
from app.models.partner import DonationPartner
from app.models.product import Product
from app.models.surplus import SurplusRecord, SurplusStatus
from app.services.audit_service import record_audit_log
from app.services.inventory_service import get_or_create_inventory
from app.services.notification_service import NotificationService
from app.services.safety_service import SafetyService
from app.utils.datetime_utils import ensure_utc, utc_now
from app.utils.validators import round_quantity
from app.websocket.manager import ws_manager


ALLOWED_TRANSITIONS: Dict[str, Set[str]] = {
    DonationStatus.AVAILABLE.value: {
        DonationStatus.REQUESTED.value,
        DonationStatus.CANCELLED.value,
    },
    DonationStatus.REQUESTED.value: {
        DonationStatus.ACCEPTED.value,
        DonationStatus.REJECTED.value,
        DonationStatus.CANCELLED.value,
    },
    DonationStatus.ACCEPTED.value: {
        DonationStatus.COLLECTED.value,
        DonationStatus.HANDED_OVER.value,
        DonationStatus.CANCELLED.value,
    },
    DonationStatus.COLLECTED.value: {
        DonationStatus.HANDED_OVER.value,
    },
    DonationStatus.REJECTED.value: set(),
    DonationStatus.HANDED_OVER.value: set(),
    DonationStatus.CANCELLED.value: set(),
}


def _generate_donation_code() -> str:
    return f"DON-{utc_now().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"


def _assert_transition(current: str, target: str) -> None:
    allowed = ALLOWED_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid donation status transition: {current} -> {target}.",
        )


def _broadcast_donation_update(donation: Donation) -> None:
    ws_manager.broadcast_sync(
        event_type="donation.status_changed",
        data={
            "donation_id": donation.id,
            "donation_code": donation.donation_code,
            "batch_id": donation.batch_id,
            "partner_id": donation.partner_id,
            "status": donation.status,
            "quantity": str(donation.quantity),
        },
        channel="donations",
    )


class DonationService:
    """Manages end-to-end food recovery donation workflow."""

    def __init__(self, notification_service: NotificationService | None = None) -> None:
        self.notification_service = notification_service or NotificationService()

    def create_donation(
        self,
        db: Session,
        *,
        batch_id: int,
        quantity,
        partner_id: Optional[int],
        surplus_record_id: Optional[int],
        scheduled_pickup_at,
        handover_notes: Optional[str],
        actor_id: int,
        ip_address: Optional[str] = None,
    ) -> Donation:
        """Create an AVAILABLE or REQUESTED donation only for safety-verified eligible batches."""
        batch = db.scalar(select(Batch).where(Batch.id == batch_id).with_for_update())
        if batch is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found.")

        product = db.get(Product, batch.product_id)
        SafetyService.assert_can_donate(batch, product)

        qty = round_quantity(quantity)
        already_reserved = round_quantity(
            db.scalar(
                select(func.coalesce(func.sum(Donation.quantity), 0)).where(
                    Donation.batch_id == batch.id,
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
        unallocated_qty = round_quantity(batch.remaining_quantity - already_reserved)
        if qty > unallocated_qty:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Donation quantity ({qty}) exceeds unallocated batch remaining quantity "
                    f"({unallocated_qty}; already reserved: {already_reserved})."
                ),
            )

        now = utc_now()
        initial_status = DonationStatus.AVAILABLE.value
        partner: Optional[DonationPartner] = None
        if partner_id is not None:
            partner = db.get(DonationPartner, partner_id)
            if partner is None or not partner.is_active:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Donation partner not found or inactive.",
                )
            if not partner.is_verified:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Donation partner must be verified before receiving donation requests.",
                )
            initial_status = DonationStatus.REQUESTED.value

        donation = Donation(
            donation_code=_generate_donation_code(),
            surplus_record_id=surplus_record_id,
            product_id=batch.product_id,
            batch_id=batch.id,
            partner_id=partner.id if partner else None,
            quantity=qty,
            status=initial_status,
            scheduled_pickup_at=ensure_utc(scheduled_pickup_at) if scheduled_pickup_at else None,
            requested_at=now if partner else None,
            handover_notes=handover_notes,
            created_by_id=actor_id,
        )
        db.add(donation)
        db.flush()

        record_audit_log(
            db,
            actor_id=actor_id,
            action="DONATION_CREATED",
            entity_type="DONATION",
            entity_id=donation.id,
            details={"status": donation.status, "batch_id": batch.id, "quantity": str(qty)},
            ip_address=ip_address,
        )
        db.commit()
        db.refresh(donation)

        if partner is not None:
            self.notification_service.send_notification(
                db,
                notification_type=NotificationType.DONATION_PARTNER_ALERT,
                channel=NotificationChannel.IN_APP,
                recipient_partner_id=partner.id,
                recipient_user_id=partner.user_id,
                title=f"New Donation Request: {donation.donation_code}",
                message=f"{qty} units of {product.name if product else 'food item'} are ready for review.",
                payload={"donation_id": donation.id, "donation_code": donation.donation_code},
            )
        _broadcast_donation_update(donation)
        return donation

    def request_partner(
        self,
        db: Session,
        donation_id: int,
        partner_id: int,
        scheduled_pickup_at,
        actor_id: int,
    ) -> Donation:
        donation = db.get(Donation, donation_id)
        if donation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")
        _assert_transition(donation.status, DonationStatus.REQUESTED.value)

        partner = db.get(DonationPartner, partner_id)
        if partner is None or not partner.is_active or not partner.is_verified:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Verified active donation partner required.",
            )

        donation.partner_id = partner.id
        donation.status = DonationStatus.REQUESTED.value
        donation.requested_at = utc_now()
        if scheduled_pickup_at:
            donation.scheduled_pickup_at = ensure_utc(scheduled_pickup_at)
        db.commit()
        db.refresh(donation)
        _broadcast_donation_update(donation)
        return donation

    def accept(self, db: Session, donation_id: int, actor_id: int) -> Donation:
        donation = db.get(Donation, donation_id)
        if donation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")
        _assert_transition(donation.status, DonationStatus.ACCEPTED.value)

        batch = db.get(Batch, donation.batch_id)
        product = db.get(Product, donation.product_id)
        SafetyService.assert_can_donate(batch, product)

        donation.status = DonationStatus.ACCEPTED.value
        donation.accepted_at = utc_now()
        record_audit_log(
            db,
            actor_id=actor_id,
            action="DONATION_ACCEPTED",
            entity_type="DONATION",
            entity_id=donation.id,
        )
        db.commit()
        db.refresh(donation)
        _broadcast_donation_update(donation)
        return donation

    def reject(self, db: Session, donation_id: int, reason: str, actor_id: int) -> Donation:
        donation = db.get(Donation, donation_id)
        if donation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")
        _assert_transition(donation.status, DonationStatus.REJECTED.value)

        donation.status = DonationStatus.REJECTED.value
        donation.rejected_at = utc_now()
        donation.rejection_reason = reason
        record_audit_log(
            db,
            actor_id=actor_id,
            action="DONATION_REJECTED",
            entity_type="DONATION",
            entity_id=donation.id,
            details={"reason": reason},
        )
        db.commit()
        db.refresh(donation)
        _broadcast_donation_update(donation)
        return donation

    def schedule_pickup(self, db: Session, donation_id: int, scheduled_pickup_at, actor_id: int) -> Donation:
        donation = db.get(Donation, donation_id)
        if donation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")
        if donation.status not in {DonationStatus.REQUESTED.value, DonationStatus.ACCEPTED.value}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot schedule pickup when donation is '{donation.status}'.",
            )
        donation.scheduled_pickup_at = ensure_utc(scheduled_pickup_at)
        db.commit()
        db.refresh(donation)
        _broadcast_donation_update(donation)
        return donation

    def mark_collected(self, db: Session, donation_id: int, actor_id: int) -> Donation:
        donation = db.get(Donation, donation_id)
        if donation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")
        _assert_transition(donation.status, DonationStatus.COLLECTED.value)

        batch = db.get(Batch, donation.batch_id)
        product = db.get(Product, donation.product_id)
        SafetyService.assert_can_donate(batch, product)

        donation.status = DonationStatus.COLLECTED.value
        donation.collected_at = utc_now()
        db.commit()
        db.refresh(donation)
        _broadcast_donation_update(donation)
        return donation

    def confirm_handover(
        self,
        db: Session,
        donation_id: int,
        handover_notes: Optional[str],
        actor_id: int,
        ip_address: Optional[str] = None,
    ) -> Donation:
        """Confirm final donation handover after re-running safety checks and deducting stock."""
        donation = db.scalar(
            select(Donation).where(Donation.id == donation_id).with_for_update()
        )
        if donation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")
        _assert_transition(donation.status, DonationStatus.HANDED_OVER.value)

        batch = db.scalar(select(Batch).where(Batch.id == donation.batch_id).with_for_update())
        product = db.get(Product, donation.product_id)
        if batch is None or product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch/product missing.")

        # Mandatory safety check right at handover
        SafetyService.assert_can_donate(batch, product)

        if batch.remaining_quantity < donation.quantity:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Insufficient remaining batch quantity to complete handover.",
            )

        now = utc_now()
        batch.remaining_quantity = round_quantity(batch.remaining_quantity - donation.quantity)
        if batch.remaining_quantity == 0:
            batch.status = BatchStatus.DEPLETED.value

        inv = get_or_create_inventory(db, product, lock=True)
        inv.total_quantity = max(0, round_quantity(inv.total_quantity - donation.quantity))
        inv.available_quantity = max(0, round_quantity(inv.available_quantity - donation.quantity))

        db.add(
            InventoryMovement(
                product_id=product.id,
                batch_id=batch.id,
                movement_type=InventoryMovementType.DONATION_HANDOVER.value,
                quantity_delta=-donation.quantity,
                balance_after=inv.available_quantity,
                reference_type="DONATION",
                reference_id=donation.id,
                notes=f"Handed over via {donation.donation_code}",
                performed_by_id=actor_id,
            )
        )

        if donation.surplus_record_id is not None:
            sr = db.get(SurplusRecord, donation.surplus_record_id)
            if sr is not None:
                sr.donated_quantity = round_quantity(sr.donated_quantity + donation.quantity)
                if batch.remaining_quantity == 0:
                    sr.status = SurplusStatus.CLEARED.value
                else:
                    sr.status = SurplusStatus.PARTIALLY_CLEARED.value

        donation.status = DonationStatus.HANDED_OVER.value
        donation.handed_over_at = now
        donation.staff_verified_by_id = actor_id
        if handover_notes:
            donation.handover_notes = handover_notes

        record_audit_log(
            db,
            actor_id=actor_id,
            action="DONATION_HANDED_OVER",
            entity_type="DONATION",
            entity_id=donation.id,
            details={"quantity": str(donation.quantity), "batch_id": batch.id},
            ip_address=ip_address,
        )
        db.commit()
        db.refresh(donation)
        _broadcast_donation_update(donation)
        return donation

    def cancel(self, db: Session, donation_id: int, reason: str, actor_id: int) -> Donation:
        donation = db.get(Donation, donation_id)
        if donation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")
        _assert_transition(donation.status, DonationStatus.CANCELLED.value)

        donation.status = DonationStatus.CANCELLED.value
        donation.cancelled_at = utc_now()
        donation.cancellation_reason = reason
        record_audit_log(
            db,
            actor_id=actor_id,
            action="DONATION_CANCELLED",
            entity_type="DONATION",
            entity_id=donation.id,
            details={"reason": reason},
        )
        db.commit()
        db.refresh(donation)
        _broadcast_donation_update(donation)
        return donation
