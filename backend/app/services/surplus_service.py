"""Surplus identification and clearance tracking service."""

from decimal import Decimal
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.batch import Batch, BatchStatus
from app.models.prediction import Prediction
from app.models.product import Product
from app.models.surplus import SurplusRecord, SurplusStatus
from app.services.safety_service import SafetyService
from app.utils.datetime_utils import remaining_hours, utc_now
from app.utils.validators import round_quantity


def assess_batch_surplus(
    db: Session,
    batch: Batch,
    actor_id: Optional[int] = None,
) -> SurplusRecord:
    """Evaluate a single batch's surplus risk and strict donation eligibility."""
    now = utc_now()
    product = db.get(Product, batch.product_id)
    safety = SafetyService.evaluate_batch(batch, product, now)

    latest_pred = db.scalar(
        select(Prediction)
        .where(Prediction.batch_id == batch.id)
        .order_by(Prediction.prediction_timestamp.desc())
        .limit(1)
    )

    recorded_qty = round_quantity(batch.remaining_quantity)
    predicted_demand: Optional[Decimal] = None
    if latest_pred is not None:
        predicted_demand = round_quantity(latest_pred.predicted_demand)
        expected_surplus = max(Decimal("0.000"), round_quantity(recorded_qty - predicted_demand))
    else:
        # Without an ML prediction, only treat near-expiry or cutoff-reached remaining stock as potential surplus
        if safety.is_near_expiry or safety.is_cutoff_reached:
            expected_surplus = recorded_qty
        else:
            expected_surplus = Decimal("0.000")

    rem_hours = max(0.0, remaining_hours(batch.expires_at, now))

    # Strict rule: NOT all unsold inventory is donation-eligible!
    donation_eligible = (
        safety.can_donate
        and expected_surplus > Decimal("0")
        and (safety.is_near_expiry or safety.is_cutoff_reached)
    )

    ineligibility_reasons: List[str] = []
    if not safety.can_donate:
        ineligibility_reasons.extend(safety.reasons)
    elif expected_surplus <= Decimal("0"):
        ineligibility_reasons.append("No excess surplus quantity identified.")
    elif not (safety.is_near_expiry or safety.is_cutoff_reached):
        ineligibility_reasons.append("Batch is not yet near expiry or past safe selling cutoff.")

    if not safety.can_donate and (safety.is_expired or batch.is_recalled or batch.is_unsafe or (product and product.is_recalled)):
        record_status = SurplusStatus.BLOCKED_SAFETY.value
    elif donation_eligible:
        record_status = SurplusStatus.DONATION_ELIGIBLE.value
    elif batch.status == BatchStatus.MARKDOWN.value and expected_surplus > Decimal("0"):
        record_status = SurplusStatus.MARKDOWN_ACTIVE.value
    else:
        record_status = SurplusStatus.IDENTIFIED.value

    record = SurplusRecord(
        product_id=batch.product_id,
        batch_id=batch.id,
        prediction_id=latest_pred.id if latest_pred else None,
        recorded_quantity=recorded_qty,
        predicted_demand=predicted_demand,
        expected_surplus=expected_surplus,
        remaining_safe_hours=Decimal(f"{rem_hours:.2f}"),
        donation_eligible=donation_eligible,
        ineligibility_reason="; ".join(ineligibility_reasons) if ineligibility_reasons else None,
        status=record_status,
        assessed_at=now,
        assessed_by_id=actor_id,
    )
    db.add(record)
    db.flush()
    return record


def run_surplus_assessment(
    db: Session,
    *,
    batch_id: Optional[int],
    actor_id: Optional[int],
) -> List[SurplusRecord]:
    """Assess one batch or all non-depleted batches with remaining stock."""
    if batch_id is not None:
        batch = db.get(Batch, batch_id)
        if batch is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found.")
        records = [assess_batch_surplus(db, batch, actor_id)]
    else:
        batches = db.scalars(
            select(Batch).where(Batch.remaining_quantity > 0).order_by(Batch.expires_at.asc())
        ).all()
        records = [assess_batch_surplus(db, b, actor_id) for b in batches]

    db.commit()
    for r in records:
        db.refresh(r)
    return records
