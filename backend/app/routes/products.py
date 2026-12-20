"""Product CRUD, search, category filtering, and deactivation routes."""

import math
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.permissions import get_client_ip, get_current_user, require_manager_or_admin
from app.database.connection import get_db
from app.models.category import Category
from app.models.inventory import Inventory
from app.models.product import Product
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.product import ProductCreate, ProductRead, ProductUpdate
from app.services.audit_service import record_audit_log
from app.utils.validators import normalize_sku, round_money, round_quantity

router = APIRouter(prefix="/products", tags=["Products"])


def _to_product_read(product: Product) -> ProductRead:
    avail = product.inventory.available_quantity if product.inventory else Decimal("0.000")
    return ProductRead(
        id=product.id,
        name=product.name,
        sku=product.sku,
        category_id=product.category_id,
        category_name=product.category.name if product.category else None,
        description=product.description,
        unit=product.unit,
        original_price=product.original_price,
        min_selling_price=product.min_selling_price,
        max_discount_percent=product.max_discount_percent,
        storage_info=product.storage_info,
        default_safe_cutoff_minutes=product.default_safe_cutoff_minutes,
        low_stock_threshold=product.low_stock_threshold,
        is_recalled=product.is_recalled,
        recall_reason=product.recall_reason,
        is_active=product.is_active,
        available_quantity=avail,
        created_at=product.created_at,
        updated_at=product.updated_at,
    )


@router.post("", response_model=ProductRead, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin),
) -> ProductRead:
    category = db.get(Category, payload.category_id)
    if category is None or not category.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active category not found.")

    sku = normalize_sku(payload.sku)
    existing = db.scalar(select(Product.id).where(Product.sku == sku))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Product with SKU '{sku}' already exists.",
        )

    product = Product(
        name=payload.name.strip(),
        sku=sku,
        category_id=category.id,
        description=payload.description,
        unit=payload.unit.strip(),
        original_price=round_money(payload.original_price),
        min_selling_price=round_money(payload.min_selling_price),
        max_discount_percent=round_money(payload.max_discount_percent),
        storage_info=payload.storage_info,
        default_safe_cutoff_minutes=payload.default_safe_cutoff_minutes,
        low_stock_threshold=round_quantity(payload.low_stock_threshold),
    )
    db.add(product)
    db.flush()

    db.add(
        Inventory(
            product_id=product.id,
            total_quantity=Decimal("0.000"),
            available_quantity=Decimal("0.000"),
            reserved_quantity=Decimal("0.000"),
            low_stock_threshold=product.low_stock_threshold,
        )
    )
    record_audit_log(
        db,
        actor_id=current_user.id,
        action="PRODUCT_CREATED",
        entity_type="PRODUCT",
        entity_id=product.id,
        details={"sku": product.sku, "original_price": str(product.original_price)},
        ip_address=get_client_ip(request),
    )
    db.commit()

    loaded = db.scalar(
        select(Product)
        .options(joinedload(Product.category), joinedload(Product.inventory))
        .where(Product.id == product.id)
    )
    return _to_product_read(loaded)


@router.get("", response_model=PaginatedResponse[ProductRead])
def list_products(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None),
    category_id: int | None = Query(default=None, gt=0),
    include_inactive: bool = Query(default=False),
    sort_by: str = Query(default="name", pattern="^(name|original_price|created_at|sku)$"),
    sort_order: str = Query(default="asc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> PaginatedResponse[ProductRead]:
    stmt = select(Product).options(joinedload(Product.category), joinedload(Product.inventory))
    count_stmt = select(func.count(Product.id))

    if not include_inactive:
        stmt = stmt.where(Product.is_active.is_(True))
        count_stmt = count_stmt.where(Product.is_active.is_(True))
    if category_id is not None:
        stmt = stmt.where(Product.category_id == category_id)
        count_stmt = count_stmt.where(Product.category_id == category_id)
    if search:
        like_term = f"%{search.strip()}%"
        cond = or_(Product.name.ilike(like_term), Product.sku.ilike(like_term))
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    sort_column = getattr(Product, sort_by)
    stmt = stmt.order_by(sort_column.desc() if sort_order == "desc" else sort_column.asc())

    total = int(db.scalar(count_stmt) or 0)
    products = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()

    return PaginatedResponse(
        items=[_to_product_read(p) for p in products],
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/{product_id}", response_model=ProductRead)
def get_product(
    product_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> ProductRead:
    product = db.scalar(
        select(Product)
        .options(joinedload(Product.category), joinedload(Product.inventory))
        .where(Product.id == product_id)
    )
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    return _to_product_read(product)


@router.patch("/{product_id}", response_model=ProductRead)
def update_product(
    product_id: int,
    payload: ProductUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin),
) -> ProductRead:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

    new_orig = round_money(payload.original_price) if payload.original_price is not None else product.original_price
    new_min = round_money(payload.min_selling_price) if payload.min_selling_price is not None else product.min_selling_price
    if new_min > new_orig:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="min_selling_price cannot exceed original_price.",
        )

    if payload.category_id is not None:
        category = db.get(Category, payload.category_id)
        if category is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")
        product.category_id = payload.category_id

    for field in (
        "name",
        "description",
        "unit",
        "storage_info",
        "default_safe_cutoff_minutes",
        "is_active",
        "is_recalled",
        "recall_reason",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(product, field, val)

    product.original_price = new_orig
    product.min_selling_price = new_min
    if payload.max_discount_percent is not None:
        product.max_discount_percent = round_money(payload.max_discount_percent)
    if payload.low_stock_threshold is not None:
        product.low_stock_threshold = round_quantity(payload.low_stock_threshold)
        inv = db.scalar(select(Inventory).where(Inventory.product_id == product.id))
        if inv is not None:
            inv.low_stock_threshold = product.low_stock_threshold

    record_audit_log(
        db,
        actor_id=current_user.id,
        action="PRODUCT_UPDATED",
        entity_type="PRODUCT",
        entity_id=product.id,
        details=payload.model_dump(exclude_none=True, mode="json"),
        ip_address=get_client_ip(request),
    )
    db.commit()

    loaded = db.scalar(
        select(Product)
        .options(joinedload(Product.category), joinedload(Product.inventory))
        .where(Product.id == product.id)
    )
    return _to_product_read(loaded)


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_product(
    product_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin),
) -> None:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    product.is_active = False
    record_audit_log(
        db,
        actor_id=current_user.id,
        action="PRODUCT_DEACTIVATED",
        entity_type="PRODUCT",
        entity_id=product.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
