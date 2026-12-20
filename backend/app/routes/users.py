"""User and Role management routes."""

import math
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.permissions import get_current_user, require_admin
from app.database.connection import get_db
from app.models.user import Role, User
from app.schemas.common import PaginatedResponse
from app.schemas.user import RoleRead, UserAdminUpdate, UserRead, UserUpdate
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/users", tags=["Users"])


def _to_user_read(user: User) -> UserRead:
    return UserRead(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        role=user.role.name,
        is_active=user.is_active,
        notification_opt_in=user.notification_opt_in,
        telegram_chat_id=user.telegram_chat_id,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


@router.get("/roles", response_model=List[RoleRead], summary="List all RBAC roles")
def list_roles(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> List[RoleRead]:
    roles = db.scalars(select(Role).order_by(Role.id.asc())).all()
    return [RoleRead.model_validate(r) for r in roles]


@router.get("/me", response_model=UserRead, summary="Get own profile details")
def get_my_profile(current_user: User = Depends(get_current_user)) -> UserRead:
    return _to_user_read(current_user)


@router.patch("/me", response_model=UserRead, summary="Update own profile preferences")
def update_my_profile(
    payload: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserRead:
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        current_user.phone = payload.phone
    if payload.notification_opt_in is not None:
        current_user.notification_opt_in = payload.notification_opt_in
    if payload.telegram_chat_id is not None:
        current_user.telegram_chat_id = payload.telegram_chat_id

    db.commit()
    db.refresh(current_user)
    loaded = db.scalar(select(User).options(joinedload(User.role)).where(User.id == current_user.id))
    return _to_user_read(loaded)


@router.get("", response_model=PaginatedResponse[UserRead], summary="List users (Admin)")
def list_users(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    role: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> PaginatedResponse[UserRead]:
    stmt = select(User).options(joinedload(User.role))
    count_stmt = select(func.count(User.id))

    if role:
        stmt = stmt.join(Role).where(Role.name == role.upper())
        count_stmt = count_stmt.join(Role).where(Role.name == role.upper())
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
        count_stmt = count_stmt.where(User.is_active == is_active)

    total = int(db.scalar(count_stmt) or 0)
    users = db.scalars(
        stmt.order_by(User.id.asc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    return PaginatedResponse(
        items=[_to_user_read(u) for u in users],
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/{user_id}", response_model=UserRead, summary="Get user by ID (Admin)")
def get_user(
    user_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> UserRead:
    user = db.scalar(select(User).options(joinedload(User.role)).where(User.id == user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return _to_user_read(user)


@router.patch("/{user_id}", response_model=UserRead, summary="Update user role/status (Admin)")
def admin_update_user(
    user_id: int,
    payload: UserAdminUpdate,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserRead:
    user = db.scalar(select(User).options(joinedload(User.role)).where(User.id == user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        user.phone = payload.phone
    if payload.notification_opt_in is not None:
        user.notification_opt_in = payload.notification_opt_in
    if payload.telegram_chat_id is not None:
        user.telegram_chat_id = payload.telegram_chat_id
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.role is not None:
        role = db.scalar(select(Role).where(Role.name == payload.role.value))
        if role is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found.")
        user.role_id = role.id

    record_audit_log(
        db,
        actor_id=admin_user.id,
        action="USER_ADMIN_UPDATED",
        entity_type="USER",
        entity_id=user.id,
        details=payload.model_dump(exclude_none=True, mode="json"),
    )
    db.commit()
    loaded = db.scalar(select(User).options(joinedload(User.role)).where(User.id == user.id))
    return _to_user_read(loaded)
