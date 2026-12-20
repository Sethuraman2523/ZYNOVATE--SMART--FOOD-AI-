"""Independent Food Safety Enforcement Engine.

Enforces non-overridable safety restrictions before sales, price approvals,
clearance eligibility, and donation handovers.
"""

from datetime import datetime
from decimal import Decimal
from typing import List

from fastapi import HTTPException, status

from app.core.config import settings
from app.models.batch import Batch, BatchStatus
from app.models.product import Product
from app.schemas.batch import SafetyEvaluationResult
from app.utils.datetime_utils import ensure_utc, remaining_hours, remaining_minutes, utc_now


class FoodSafetyViolationError(HTTPException):
    """Raised when an operation violates a mandatory food safety rule."""

    def __init__(self, reasons: List[str]) -> None:
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "FOOD_SAFETY_VIOLATION",
                "message": "Operation blocked by food safety engine.",
                "reasons": reasons,
            },
        )
        self.reasons = reasons


class SafetyService:
    """Stateless, authoritative food safety validator."""

    @staticmethod
    def evaluate_batch(
        batch: Batch,
        product: Product | None = None,
        now: datetime | None = None,
    ) -> SafetyEvaluationResult:
        """Compute full safety eligibility flags for a product batch."""
        current_time = ensure_utc(now) if now else utc_now()
        prod = product or batch.product

        expires_at = ensure_utc(batch.expires_at)
        cutoff_at = ensure_utc(batch.safe_selling_cutoff_at)

        mins_to_cutoff = remaining_minutes(cutoff_at, current_time)
        hrs_to_expiry = remaining_hours(expires_at, current_time)

        is_expired = current_time >= expires_at or batch.status == BatchStatus.EXPIRED.value
        is_cutoff_reached = current_time >= cutoff_at or batch.status == BatchStatus.CUTOFF_REACHED.value
        is_near_expiry = (not is_expired) and hrs_to_expiry <= float(settings.NEAR_EXPIRY_WINDOW_HOURS)

        reasons: List[str] = []
        can_sell = True
        can_markdown = True
        can_donate = True

        # Product-level recall overrides everything
        if prod is not None and prod.is_recalled:
            msg = "Product is recalled."
            if prod.recall_reason:
                msg = f"Product is recalled: {prod.recall_reason}"
            reasons.append(msg)
            can_sell = can_markdown = can_donate = False

        if batch.is_recalled or batch.status == BatchStatus.RECALLED.value:
            reasons.append("Batch is recalled.")
            can_sell = can_markdown = can_donate = False

        if batch.is_unsafe or batch.status == BatchStatus.UNSAFE.value:
            reasons.append("Batch is flagged as unsafe.")
            can_sell = can_markdown = can_donate = False

        if is_expired:
            reasons.append("Batch is expired and cannot be sold or donated.")
            can_sell = can_markdown = can_donate = False

        if is_cutoff_reached and not is_expired:
            reasons.append("Batch has passed its safe selling cutoff time.")
            can_sell = False
            can_markdown = False
            # Past selling cutoff may still be donated only before expiry AND if staff verified!

        if not batch.is_safety_verified:
            reasons.append("Batch has not been safety-verified by staff.")
            can_markdown = False
            can_donate = False

        if batch.remaining_quantity <= Decimal("0"):
            reasons.append("Batch has no remaining quantity.")
            can_sell = can_markdown = can_donate = False

        if prod is not None and not prod.is_active:
            reasons.append("Product is deactivated.")
            can_sell = can_markdown = False

        return SafetyEvaluationResult(
            batch_id=batch.id,
            batch_code=batch.batch_code,
            product_id=batch.product_id,
            can_sell=can_sell,
            can_markdown=can_markdown,
            can_donate=can_donate,
            is_expired=is_expired,
            is_cutoff_reached=is_cutoff_reached,
            is_near_expiry=is_near_expiry,
            remaining_minutes_to_cutoff=mins_to_cutoff,
            remaining_hours_to_expiry=hrs_to_expiry,
            reasons=reasons,
        )

    @classmethod
    def assert_can_sell(cls, batch: Batch, product: Product | None = None, now: datetime | None = None) -> SafetyEvaluationResult:
        """Raise FoodSafetyViolationError if batch cannot be legally sold."""
        evaluation = cls.evaluate_batch(batch, product, now)
        if not evaluation.can_sell:
            blocking = [
                r for r in evaluation.reasons
                if "staff" not in r.lower()  # normal verified check only blocks clearance/donation
            ]
            raise FoodSafetyViolationError(blocking or evaluation.reasons)
        return evaluation

    @classmethod
    def assert_can_markdown(cls, batch: Batch, product: Product | None = None, now: datetime | None = None) -> SafetyEvaluationResult:
        """Raise FoodSafetyViolationError if batch cannot enter markdown/clearance pricing."""
        evaluation = cls.evaluate_batch(batch, product, now)
        if not evaluation.can_markdown:
            raise FoodSafetyViolationError(evaluation.reasons)
        return evaluation

    @classmethod
    def assert_can_donate(cls, batch: Batch, product: Product | None = None, now: datetime | None = None) -> SafetyEvaluationResult:
        """Raise FoodSafetyViolationError if batch is ineligible for food donation."""
        evaluation = cls.evaluate_batch(batch, product, now)
        if not evaluation.can_donate:
            raise FoodSafetyViolationError(evaluation.reasons)
        return evaluation
