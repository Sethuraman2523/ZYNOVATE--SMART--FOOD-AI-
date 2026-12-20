"""Sales transaction and reporting routes."""

from datetime import datetime
import math
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.permissions import get_client_ip, require_store_staff
from app.database.connection import get_db
from app.models.sale import Sale
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.sale import (
    ProductSalesReportItem,
    SaleCreate,
    SaleItemRead,
    SaleRead,
    SalesSummaryBucket,
)
from app.services.sales_service import (
    create_sale,
    get_product_sales_report,
    get_sales_time_summary,
)

router = APIRouter(prefix="/sales", tags=["Sales"])


def _to_sale_read(sale: Sale) -> SaleRead:
    return SaleRead(
        id=sale.id,
        sale_number=sale.sale_number,
        cashier_id=sale.cashier_id,
        customer_reference=sale.customer_reference,
        payment_method=sale.payment_method,
        total_items=sale.total_items,
        gross_amount=sale.gross_amount,
        discount_amount=sale.discount_amount,
        total_amount=sale.total_amount,
        markdown_revenue=sale.markdown_revenue,
        sold_at=sale.sold_at,
        notes=sale.notes,
        items=[SaleItemRead.model_validate(item) for item in sale.items],
        created_at=sale.created_at,
    )


@router.post("", response_model=SaleRead, status_code=status.HTTP_201_CREATED)
def record_sale(
    payload: SaleCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_staff),
) -> SaleRead:
    sale = create_sale(db, payload, current_user.id, ip_address=get_client_ip(request))
    return _to_sale_read(sale)


@router.get("/reports/by-product", response_model=List[ProductSalesReportItem])
def product_sales_report(
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> List[ProductSalesReportItem]:
    return get_product_sales_report(db, days=days)


@router.get("/reports/summary", response_model=List[SalesSummaryBucket])
def sales_summary_report(
    granularity: str = Query(default="daily", pattern="^(hourly|daily)$"),
    days: int = Query(default=14, ge=1, le=365),
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> List[SalesSummaryBucket]:
    return get_sales_time_summary(db, granularity=granularity, days=days)


@router.get("", response_model=PaginatedResponse[SaleRead])
def list_sales(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    payment_method: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> PaginatedResponse[SaleRead]:
    stmt = select(Sale).options(joinedload(Sale.items))
    count_stmt = select(func.count(Sale.id))

    if date_from is not None:
        stmt = stmt.where(Sale.sold_at >= date_from)
        count_stmt = count_stmt.where(Sale.sold_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(Sale.sold_at <= date_to)
        count_stmt = count_stmt.where(Sale.sold_at <= date_to)
    if payment_method:
        pm = payment_method.strip().upper()
        stmt = stmt.where(Sale.payment_method == pm)
        count_stmt = count_stmt.where(Sale.payment_method == pm)

    total = int(db.scalar(count_stmt) or 0)
    sales = db.scalars(
        stmt.order_by(Sale.sold_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).unique().all()

    return PaginatedResponse(
        items=[_to_sale_read(s) for s in sales],
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/{sale_id}", response_model=SaleRead)
def get_sale(
    sale_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> SaleRead:
    sale = db.scalar(select(Sale).options(joinedload(Sale.items)).where(Sale.id == sale_id))
    if sale is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sale not found.")
    return _to_sale_read(sale)
