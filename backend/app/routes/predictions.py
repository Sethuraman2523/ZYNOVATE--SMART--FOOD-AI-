"""ML demand prediction routes."""

import math

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import get_client_ip, require_store_staff
from app.database.connection import get_db
from app.models.batch import Batch
from app.models.prediction import Prediction
from app.models.product import Product
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.prediction import PredictionRead, PredictionRequestCreate
from app.services.prediction_service import PredictionService

router = APIRouter(prefix="/predictions", tags=["Predictions"])


def _bulk_to_prediction_reads(db: Session, rows: list[Prediction]) -> list[PredictionRead]:
    """Serialize predictions using bulk IN queries to avoid N+1 round-trips."""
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
        PredictionRead(
            id=pred.id,
            product_id=pred.product_id,
            product_name=products.get(pred.product_id),
            batch_id=pred.batch_id,
            batch_code=batches.get(pred.batch_id),
            predicted_demand=pred.predicted_demand,
            expected_surplus_quantity=pred.expected_surplus_quantity,
            prediction_horizon_hours=pred.prediction_horizon_hours,
            model_version=pred.model_version,
            prediction_timestamp=pred.prediction_timestamp,
            request_payload=pred.request_payload,
            raw_response=pred.raw_response,
            requested_by_id=pred.requested_by_id,
            created_at=pred.created_at,
        )
        for pred in rows
    ]


def _to_prediction_read(db: Session, pred: Prediction) -> PredictionRead:
    return _bulk_to_prediction_reads(db, [pred])[0]


@router.post("", response_model=PredictionRead, status_code=status.HTTP_201_CREATED)
async def create_prediction(
    payload: PredictionRequestCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_staff),
) -> PredictionRead:
    service = PredictionService()
    record = await service.request_prediction(
        db,
        batch_id=payload.batch_id,
        prediction_horizon_hours=payload.prediction_horizon_hours,
        lookback_days=payload.lookback_days,
        actor_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    return _to_prediction_read(db, record)


@router.get("", response_model=PaginatedResponse[PredictionRead])
def list_predictions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    product_id: int | None = Query(default=None, gt=0),
    batch_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> PaginatedResponse[PredictionRead]:
    stmt = select(Prediction)
    count_stmt = select(func.count(Prediction.id))

    if product_id is not None:
        stmt = stmt.where(Prediction.product_id == product_id)
        count_stmt = count_stmt.where(Prediction.product_id == product_id)
    if batch_id is not None:
        stmt = stmt.where(Prediction.batch_id == batch_id)
        count_stmt = count_stmt.where(Prediction.batch_id == batch_id)

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(Prediction.prediction_timestamp.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse(
        items=_bulk_to_prediction_reads(db, list(rows)),
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/{prediction_id}", response_model=PredictionRead)
def get_prediction(
    prediction_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> PredictionRead:
    pred = db.get(Prediction, prediction_id)
    if pred is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prediction not found.")
    return _to_prediction_read(db, pred)
