"""Dynamic pricing recommendation, approval, manual override, and history routes."""

import math

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import (
    get_client_ip,
    require_manager_or_admin,
    require_store_staff,
)
from app.database.connection import get_db
from app.models.batch import Batch
from app.models.price_history import PriceHistory
from app.models.product import Product
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.pricing import (
    ManualPriceUpdateRequest,
    PriceHistoryRead,
    PricingApprovalRequest,
    PricingRecommendRequest,
    PricingRejectionRequest,
)
from app.services.pricing_service import PricingService

router = APIRouter(prefix="/pricing", tags=["Dynamic Pricing"])


def _bulk_to_price_reads(db: Session, rows: list[PriceHistory]) -> list[PriceHistoryRead]:
    """Serialize price history rows using bulk IN queries to avoid N+1 round-trips."""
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
        PriceHistoryRead(
            id=entry.id,
            product_id=entry.product_id,
            product_name=products.get(entry.product_id),
            batch_id=entry.batch_id,
            batch_code=batches.get(entry.batch_id),
            prediction_id=entry.prediction_id,
            previous_price=entry.previous_price,
            recommended_price=entry.recommended_price,
            approved_price=entry.approved_price,
            discount_percentage=entry.discount_percentage,
            expected_sales=entry.expected_sales,
            expected_revenue=entry.expected_revenue,
            expected_remaining_stock=entry.expected_remaining_stock,
            optimization_timestamp=entry.optimization_timestamp,
            status=entry.status,
            source=entry.source,
            reason=entry.reason,
            rejection_reason=entry.rejection_reason,
            requested_by_id=entry.requested_by_id,
            approved_by_id=entry.approved_by_id,
            approved_at=entry.approved_at,
            handling_duration_seconds=entry.handling_duration_seconds,
            created_at=entry.created_at,
        )
        for entry in rows
    ]


def _to_price_read(db: Session, entry: PriceHistory) -> PriceHistoryRead:
    return _bulk_to_price_reads(db, [entry])[0]


@router.post("/recommend", response_model=PriceHistoryRead, status_code=status.HTTP_201_CREATED)
async def recommend_price(
    payload: PricingRecommendRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_staff),
) -> PriceHistoryRead:
    service = PricingService()
    entry = await service.request_recommendation(
        db,
        batch_id=payload.batch_id,
        prediction_id=payload.prediction_id,
        predicted_demand_override=payload.predicted_demand_override,
        actor_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    return _to_price_read(db, entry)


@router.post("/{price_history_id}/approve", response_model=PriceHistoryRead)
def approve_price(
    price_history_id: int,
    payload: PricingApprovalRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin),
) -> PriceHistoryRead:
    service = PricingService()
    entry = service.approve_price(
        db,
        price_history_id=price_history_id,
        approved_price=payload.approved_price,
        reason=payload.reason,
        actor_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    return _to_price_read(db, entry)


@router.post("/{price_history_id}/reject", response_model=PriceHistoryRead)
def reject_price(
    price_history_id: int,
    payload: PricingRejectionRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin),
) -> PriceHistoryRead:
    service = PricingService()
    entry = service.reject_price(
        db,
        price_history_id=price_history_id,
        rejection_reason=payload.rejection_reason,
        actor_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    return _to_price_read(db, entry)


@router.post("/manual", response_model=PriceHistoryRead, status_code=status.HTTP_201_CREATED)
def manual_price_update(
    payload: ManualPriceUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin),
) -> PriceHistoryRead:
    service = PricingService()
    entry = service.apply_manual_price(
        db,
        batch_id=payload.batch_id,
        new_price=payload.new_price,
        reason=payload.reason,
        actor_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    return _to_price_read(db, entry)


@router.get("/history", response_model=PaginatedResponse[PriceHistoryRead])
def list_price_history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    product_id: int | None = Query(default=None, gt=0),
    batch_id: int | None = Query(default=None, gt=0),
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> PaginatedResponse[PriceHistoryRead]:
    stmt = select(PriceHistory)
    count_stmt = select(func.count(PriceHistory.id))

    if product_id is not None:
        stmt = stmt.where(PriceHistory.product_id == product_id)
        count_stmt = count_stmt.where(PriceHistory.product_id == product_id)
    if batch_id is not None:
        stmt = stmt.where(PriceHistory.batch_id == batch_id)
        count_stmt = count_stmt.where(PriceHistory.batch_id == batch_id)
    if status_filter:
        stmt = stmt.where(PriceHistory.status == status_filter.upper())
        count_stmt = count_stmt.where(PriceHistory.status == status_filter.upper())

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(PriceHistory.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse(
        items=_bulk_to_price_reads(db, list(rows)),
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )
