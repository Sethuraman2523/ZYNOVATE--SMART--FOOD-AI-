"""Database-driven analytics and reporting routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.permissions import require_manager_or_admin, require_store_staff
from app.database.connection import get_db
from app.models.user import User
from app.schemas.analytics import AnalyticsOverviewResponse, AnalyticsSummaryResponse
from app.services.analytics_service import (
    compute_analytics_overview,
    compute_time_series_summary,
)

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/overview", response_model=AnalyticsOverviewResponse)
def get_overview(
    period: str = Query(default="monthly", pattern="^(daily|weekly|monthly|quarterly|all)$"),
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> AnalyticsOverviewResponse:
    return compute_analytics_overview(db, period=period)


@router.get("/summary", response_model=AnalyticsSummaryResponse)
def get_summary(
    granularity: str = Query(default="daily", pattern="^(daily|weekly|monthly)$"),
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
    _: User = Depends(require_manager_or_admin),
) -> AnalyticsSummaryResponse:
    return compute_time_series_summary(db, granularity=granularity, days=days)
