"""Notification schemas."""

from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field

from app.models.notification import NotificationChannel, NotificationType


class NotificationCreate(BaseModel):
    recipient_user_id: Optional[int] = Field(default=None, gt=0)
    recipient_partner_id: Optional[int] = Field(default=None, gt=0)
    notification_type: NotificationType
    channel: NotificationChannel = NotificationChannel.IN_APP
    title: str = Field(min_length=2, max_length=200)
    message: str = Field(min_length=2, max_length=2000)
    payload: Optional[Dict[str, Any]] = None


class NotificationRead(BaseModel):
    id: int
    recipient_user_id: Optional[int] = None
    recipient_partner_id: Optional[int] = None
    notification_type: str
    channel: str
    title: str
    message: str
    payload: Optional[Dict[str, Any]] = None
    delivery_status: str
    error_message: Optional[str] = None
    external_message_id: Optional[str] = None
    sent_at: Optional[datetime] = None
    is_read: bool
    read_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}
