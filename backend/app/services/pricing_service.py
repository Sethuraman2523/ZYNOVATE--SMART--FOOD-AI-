"""Dynamic pricing optimization workflow with boundary & food safety enforcement."""

from decimal import Decimal
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.pricing_client import (
    PricingClient,
    PricingOptimizationRequest,
    PricingServiceError,
)
from app.models.batch import Batch, BatchStatus
from app.models.prediction import Prediction
from app.models.price_history import PriceChangeStatus, PriceHistory
from app.models.product import Product
from app.services.audit_service import record_audit_log
from app.services.safety_service import FoodSafetyViolationError, SafetyService
from app.utils.datetime_utils import ensure_utc, remaining_hours, utc_now
from app.utils.validators import calculate_discount_percentage, round_money, round_quantity
from app.websocket.manager import ws_manager


def _validate_price_bounds(product: Product, original_price: Decimal, target_price: Decimal) -> Decimal:
    """Ensure price stays strictly within store-approved min price and max discount bounds."""
    price = round_money(target_price)
    if price < product.min_selling_price:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Price {price} violates store-approved minimum selling price "
                f"{product.min_selling_price}."
            ),
        )
    if price > original_price:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Price {price} cannot exceed original price {original_price}.",
        )
    discount_pct = calculate_discount_percentage(original_price, price)
    if discount_pct > product.max_discount_percent:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Discount {discount_pct}% exceeds maximum allowed discount "
                f"{product.max_discount_percent}%."
            ),
        )
    return discount_pct


class PricingService:
    """Coordinates dynamic pricing recommendations, approval workflow, and audit history."""

    def __init__(self, pricing_client: PricingClient | None = None) -> None:
        self.pricing_client = pricing_client or PricingClient()

    async def request_recommendation(
        self,
        db: Session,
        *,
        batch_id: int,
        prediction_id: Optional[int],
        predicted_demand_override: Optional[Decimal],
        actor_id: int,
        ip_address: Optional[str] = None,
    ) -> PriceHistory:
        """Call external pricing optimization engine and store validated recommendation."""
        batch = db.get(Batch, batch_id)
        if batch is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found.")

        product = db.get(Product, batch.product_id)
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

        # Food safety check blocks recommendations for expired/recalled/unsafe/unverified batches
        SafetyService.assert_can_markdown(batch, product)

        prediction: Optional[Prediction] = None
        if predicted_demand_override is not None:
            predicted_demand = float(predicted_demand_override)
        elif prediction_id is not None:
            prediction = db.get(Prediction, prediction_id)
            if prediction is None or prediction.batch_id != batch.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Prediction not found for this batch.",
                )
            predicted_demand = float(prediction.predicted_demand)
        else:
            prediction = db.scalar(
                select(Prediction)
                .where(Prediction.batch_id == batch.id)
                .order_by(Prediction.prediction_timestamp.desc())
                .limit(1)
            )
            if prediction is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        "No stored ML prediction found for this batch. Run /api/v1/predictions "
                        "first or supply predicted_demand_override."
                    ),
                )
            predicted_demand = float(prediction.predicted_demand)

        now_utc = utc_now()
        expires_utc = ensure_utc(batch.expires_at)
        cutoff_utc = ensure_utc(batch.safe_selling_cutoff_at)
        safe_cutoff_hours = max(0.0, round((expires_utc - cutoff_utc).total_seconds() / 3600.0, 4))

        req = PricingOptimizationRequest(
            product_id=product.id,
            batch_id=batch.id,
            predicted_demand=predicted_demand,
            current_stock=float(batch.remaining_quantity),
            original_price=float(batch.original_price),
            current_price=float(batch.current_price),
            remaining_shelf_life_hours=max(0.0, remaining_hours(expires_utc, now_utc)),
            min_approved_price=float(product.min_selling_price),
            max_discount_percent=float(product.max_discount_percent),
            product_name=product.name,
            expiry_datetime=expires_utc.strftime("%Y-%m-%d %H:%M:%S"),
            safe_cutoff_hours=safe_cutoff_hours,
            current_time=now_utc.strftime("%Y-%m-%d %H:%M:%S"),
        )

        try:
            opt_response, _ = await self.pricing_client.optimize(req)
        except PricingServiceError as exc:
            err_code = "PRICING_ENGINE_BLOCKED" if exc.status_code == 409 else "PRICING_SERVICE_UNAVAILABLE"
            raise HTTPException(
                status_code=exc.status_code,
                detail={"code": err_code, "message": exc.message},
            ) from exc

        recommended_price = round_money(opt_response.recommended_price)
        discount_pct = _validate_price_bounds(product, batch.original_price, recommended_price)

        entry = PriceHistory(
            product_id=product.id,
            batch_id=batch.id,
            prediction_id=prediction.id if prediction else None,
            previous_price=round_money(batch.current_price),
            recommended_price=recommended_price,
            discount_percentage=discount_pct,
            expected_sales=round_quantity(opt_response.expected_sales),
            expected_revenue=round_money(opt_response.expected_revenue),
            expected_remaining_stock=round_quantity(opt_response.expected_remaining_stock),
            optimization_timestamp=opt_response.optimization_timestamp,
            status=PriceChangeStatus.RECOMMENDED.value,
            source="EXTERNAL_PRICING_ENGINE",
            reason=opt_response.rationale,
            requested_by_id=actor_id,
        )
        db.add(entry)
        db.flush()

        record_audit_log(
            db,
            actor_id=actor_id,
            action="PRICE_RECOMMENDED",
            entity_type="PRICE_HISTORY",
            entity_id=entry.id,
            details={
                "batch_id": batch.id,
                "previous_price": str(entry.previous_price),
                "recommended_price": str(entry.recommended_price),
                "discount_percentage": str(entry.discount_percentage),
            },
            ip_address=ip_address,
        )
        db.commit()
        db.refresh(entry)
        return entry

    def approve_price(
        self,
        db: Session,
        *,
        price_history_id: int,
        approved_price: Optional[Decimal],
        reason: Optional[str],
        actor_id: int,
        ip_address: Optional[str] = None,
    ) -> PriceHistory:
        """Approve a recommended price change after re-validating safety and bounds."""
        entry = db.scalar(
            select(PriceHistory)
            .where(PriceHistory.id == price_history_id)
            .with_for_update()
        )
        if entry is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pricing recommendation not found.",
            )
        if entry.status != PriceChangeStatus.RECOMMENDED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot approve entry in status '{entry.status}'.",
            )

        batch = db.scalar(select(Batch).where(Batch.id == entry.batch_id).with_for_update())
        product = db.get(Product, entry.product_id)
        if batch is None or product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch/product missing.")

        # Mandatory safety check before approving any price change
        try:
            SafetyService.assert_can_markdown(batch, product)
        except FoodSafetyViolationError as exc:
            entry.status = PriceChangeStatus.AUTO_BLOCKED_SAFETY.value
            entry.rejection_reason = "; ".join(exc.reasons)
            record_audit_log(
                db,
                actor_id=actor_id,
                action="PRICE_APPROVAL_BLOCKED_SAFETY",
                entity_type="PRICE_HISTORY",
                entity_id=entry.id,
                details={"reasons": exc.reasons},
                ip_address=ip_address,
            )
            db.commit()
            raise

        final_price = round_money(approved_price if approved_price is not None else entry.recommended_price)
        discount_pct = _validate_price_bounds(product, batch.original_price, final_price)

        now = utc_now()
        entry.previous_price = round_money(batch.current_price)
        entry.approved_price = final_price
        entry.discount_percentage = discount_pct
        entry.status = PriceChangeStatus.APPROVED.value
        entry.approved_by_id = actor_id
        entry.approved_at = now
        if reason:
            entry.reason = reason
        if entry.created_at:
            entry.handling_duration_seconds = max(
                0, int((now - ensure_utc(entry.created_at)).total_seconds())
            )

        batch.current_price = final_price
        if final_price < batch.original_price:
            batch.status = BatchStatus.MARKDOWN.value
            if batch.markdown_started_at is None:
                batch.markdown_started_at = now

        record_audit_log(
            db,
            actor_id=actor_id,
            action="PRICE_APPROVED",
            entity_type="PRICE_HISTORY",
            entity_id=entry.id,
            details={
                "batch_id": batch.id,
                "previous_price": str(entry.previous_price),
                "approved_price": str(final_price),
                "discount_percentage": str(discount_pct),
            },
            ip_address=ip_address,
        )
        db.commit()
        db.refresh(entry)

        ws_manager.broadcast_sync(
            event_type="price.approved",
            data={
                "price_history_id": entry.id,
                "product_id": product.id,
                "batch_id": batch.id,
                "batch_code": batch.batch_code,
                "previous_price": str(entry.previous_price),
                "new_price": str(final_price),
                "discount_percentage": str(discount_pct),
            },
            channel="pricing",
        )
        return entry

    def reject_price(
        self,
        db: Session,
        *,
        price_history_id: int,
        rejection_reason: str,
        actor_id: int,
        ip_address: Optional[str] = None,
    ) -> PriceHistory:
        """Reject a pending pricing recommendation with mandatory audit reason."""
        entry = db.get(PriceHistory, price_history_id)
        if entry is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pricing recommendation not found.",
            )
        if entry.status != PriceChangeStatus.RECOMMENDED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot reject entry in status '{entry.status}'.",
            )

        entry.status = PriceChangeStatus.REJECTED.value
        entry.rejection_reason = rejection_reason
        entry.approved_by_id = actor_id
        entry.approved_at = utc_now()

        record_audit_log(
            db,
            actor_id=actor_id,
            action="PRICE_REJECTED",
            entity_type="PRICE_HISTORY",
            entity_id=entry.id,
            details={"reason": rejection_reason},
            ip_address=ip_address,
        )
        db.commit()
        db.refresh(entry)
        return entry

    def apply_manual_price(
        self,
        db: Session,
        *,
        batch_id: int,
        new_price: Decimal,
        reason: str,
        actor_id: int,
        ip_address: Optional[str] = None,
    ) -> PriceHistory:
        """Apply a manager-approved manual price change subject to safety and bounds."""
        batch = db.scalar(select(Batch).where(Batch.id == batch_id).with_for_update())
        if batch is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found.")
        product = db.get(Product, batch.product_id)
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

        SafetyService.assert_can_markdown(batch, product)
        target_price = round_money(new_price)
        discount_pct = _validate_price_bounds(product, batch.original_price, target_price)

        now = utc_now()
        entry = PriceHistory(
            product_id=product.id,
            batch_id=batch.id,
            previous_price=round_money(batch.current_price),
            recommended_price=target_price,
            approved_price=target_price,
            discount_percentage=discount_pct,
            status=PriceChangeStatus.APPROVED.value,
            source="MANUAL",
            reason=reason,
            requested_by_id=actor_id,
            approved_by_id=actor_id,
            approved_at=now,
            handling_duration_seconds=0,
        )
        batch.current_price = target_price
        if target_price < batch.original_price:
            batch.status = BatchStatus.MARKDOWN.value
            if batch.markdown_started_at is None:
                batch.markdown_started_at = now

        db.add(entry)
        db.flush()
        record_audit_log(
            db,
            actor_id=actor_id,
            action="PRICE_MANUAL_UPDATED",
            entity_type="PRICE_HISTORY",
            entity_id=entry.id,
            details={
                "batch_id": batch.id,
                "previous_price": str(entry.previous_price),
                "new_price": str(target_price),
                "reason": reason,
            },
            ip_address=ip_address,
        )
        db.commit()
        db.refresh(entry)

        ws_manager.broadcast_sync(
            event_type="price.approved",
            data={
                "price_history_id": entry.id,
                "product_id": product.id,
                "batch_id": batch.id,
                "batch_code": batch.batch_code,
                "previous_price": str(entry.previous_price),
                "new_price": str(target_price),
                "discount_percentage": str(discount_pct),
            },
            channel="pricing",
        )
        return entry
