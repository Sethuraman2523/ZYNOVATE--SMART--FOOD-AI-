"""Notification management and dispatch routes."""

import math
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import get_current_user, require_store_staff
from app.database.connection import get_db
from app.models.notification import Notification
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.notification import NotificationCreate, NotificationRead
from app.services.notification_service import NotificationService
from app.utils.datetime_utils import utc_now

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=PaginatedResponse[NotificationRead])
def list_notifications(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    unread_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PaginatedResponse[NotificationRead]:
    stmt = select(Notification)
    count_stmt = select(func.count(Notification.id))

    if current_user.role.name not in {"ADMIN", "STORE_MANAGER"}:
        stmt = stmt.where(Notification.recipient_user_id == current_user.id)
        count_stmt = count_stmt.where(Notification.recipient_user_id == current_user.id)

    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
        count_stmt = count_stmt.where(Notification.is_read.is_(False))

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(Notification.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse(
        items=[NotificationRead.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.post("/send", response_model=NotificationRead, status_code=status.HTTP_201_CREATED)
def send_notification(
    payload: NotificationCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> NotificationRead:
    service = NotificationService()
    record = service.send_notification(
        db,
        notification_type=payload.notification_type,
        channel=payload.channel,
        recipient_user_id=payload.recipient_user_id,
        recipient_partner_id=payload.recipient_partner_id,
        title=payload.title,
        message=payload.message,
        payload=payload.payload,
    )
    return NotificationRead.model_validate(record)


@router.post("/broadcast-partners", response_model=List[NotificationRead], status_code=status.HTTP_201_CREATED)
def broadcast_to_verified_partners(
    title: str = Query(min_length=2, max_length=200),
    message: str = Query(min_length=2, max_length=2000),
    db: Session = Depends(get_db),
    _: User = Depends(require_store_staff),
) -> List[NotificationRead]:
    service = NotificationService()
    records = service.notify_verified_partners(db, title=title, message=message)
    return [NotificationRead.model_validate(r) for r in records]


@router.post("/{notification_id}/read", response_model=NotificationRead)
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> NotificationRead:
    notif = db.get(Notification, notification_id)
    if notif is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    if current_user.role.name not in {"ADMIN", "STORE_MANAGER"}:
        if notif.recipient_user_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not permitted.")
    notif.is_read = True
    notif.read_at = utc_now()
    db.commit()
    db.refresh(notif)
    return NotificationRead.model_validate(notif)
