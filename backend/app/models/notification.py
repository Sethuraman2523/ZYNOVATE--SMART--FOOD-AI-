"""Notification ORM model."""

import enum
from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class NotificationType(str, enum.Enum):
    """Supported notification event types."""

    CUSTOMER_PROMO = "CUSTOMER_PROMO"
    NEAR_EXPIRY = "NEAR_EXPIRY"
    SURPLUS_ALERT = "SURPLUS_ALERT"
    DONATION_PARTNER_ALERT = "DONATION_PARTNER_ALERT"
    DONATION_STATUS_UPDATE = "DONATION_STATUS_UPDATE"
    SAFETY_ALERT = "SAFETY_ALERT"


class NotificationChannel(str, enum.Enum):
    """Notification delivery channels."""

    IN_APP = "IN_APP"
    TELEGRAM = "TELEGRAM"
    WEBSOCKET = "WEBSOCKET"


class DeliveryStatus(str, enum.Enum):
    """Notification dispatch status."""

    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"
    SKIPPED_OPT_OUT = "SKIPPED_OPT_OUT"
    SKIPPED_DISABLED = "SKIPPED_DISABLED"


class Notification(Base, TimestampMixin):
    """Persistent notification record with delivery status and error logging."""

    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(
            "notification_type IN ('CUSTOMER_PROMO', 'NEAR_EXPIRY', 'SURPLUS_ALERT', 'DONATION_PARTNER_ALERT', 'DONATION_STATUS_UPDATE', 'SAFETY_ALERT')",
            name="ck_notifications_valid_type",
        ),
        CheckConstraint(
            "channel IN ('IN_APP', 'TELEGRAM', 'WEBSOCKET')",
            name="ck_notifications_valid_channel",
        ),
        CheckConstraint(
            "delivery_status IN ('PENDING', 'SENT', 'FAILED', 'SKIPPED_OPT_OUT', 'SKIPPED_DISABLED')",
            name="ck_notifications_valid_delivery_status",
        ),
        Index("ix_notifications_user_read", "recipient_user_id", "is_read"),
        Index("ix_notifications_delivery_status", "delivery_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recipient_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    recipient_partner_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("donation_partners.id", ondelete="SET NULL"), nullable=True, index=True
    )
    notification_type: Mapped[str] = mapped_column(String(40), nullable=False)
    channel: Mapped[str] = mapped_column(String(24), nullable=False, default=NotificationChannel.IN_APP.value)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    delivery_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=DeliveryStatus.PENDING.value
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    external_message_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
