"""Notification service handling in-app persistence, opt-in checks, Telegram & WebSockets."""

from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.integrations.telegram_client import TelegramClient
from app.models.notification import (
    DeliveryStatus,
    Notification,
    NotificationChannel,
    NotificationType,
)
from app.models.partner import DonationPartner
from app.models.user import User
from app.utils.datetime_utils import utc_now
from app.websocket.manager import ws_manager

logger = get_logger(__name__)


class NotificationService:
    """Create, dispatch, and record delivery status for notifications."""

    def __init__(self, telegram_client: TelegramClient | None = None) -> None:
        self.telegram_client = telegram_client or TelegramClient()

    def send_notification(
        self,
        db: Session,
        *,
        notification_type: NotificationType | str,
        title: str,
        message: str,
        channel: NotificationChannel | str = NotificationChannel.IN_APP,
        recipient_user_id: Optional[int] = None,
        recipient_partner_id: Optional[int] = None,
        payload: Optional[Dict[str, Any]] = None,
        commit: bool = True,
    ) -> Notification:
        """Persist a notification and dispatch it respecting user/partner opt-in."""
        notif_type_str = (
            notification_type.value
            if isinstance(notification_type, NotificationType)
            else str(notification_type)
        )
        channel_str = channel.value if isinstance(channel, NotificationChannel) else str(channel)

        user: Optional[User] = None
        partner: Optional[DonationPartner] = None
        chat_id: Optional[str] = None
        opted_in = True

        if recipient_user_id is not None:
            user = db.get(User, recipient_user_id)
            if user is not None:
                opted_in = bool(user.notification_opt_in)
                chat_id = user.telegram_chat_id

        if recipient_partner_id is not None:
            partner = db.get(DonationPartner, recipient_partner_id)
            if partner is not None:
                opted_in = opted_in and bool(partner.notification_opt_in)
                if not chat_id:
                    chat_id = partner.telegram_chat_id

        record = Notification(
            recipient_user_id=recipient_user_id,
            recipient_partner_id=recipient_partner_id,
            notification_type=notif_type_str,
            channel=channel_str,
            title=title,
            message=message,
            payload=payload,
            delivery_status=DeliveryStatus.PENDING.value,
        )
        db.add(record)
        db.flush()

        # Respect opt-in preferences for promotional / external outreach
        if not opted_in and notif_type_str in {
            NotificationType.CUSTOMER_PROMO.value,
            NotificationType.DONATION_PARTNER_ALERT.value,
        }:
            record.delivery_status = DeliveryStatus.SKIPPED_OPT_OUT.value
            record.error_message = "Recipient has opted out of notifications."
        elif channel_str == NotificationChannel.TELEGRAM.value:
            formatted = f"{title}\n\n{message}"
            target_chat_id = chat_id or (
                settings.TELEGRAM_DEFAULT_CHAT_ID
                if recipient_user_id is None and recipient_partner_id is None
                else ""
            )
            result = self.telegram_client.send_message(target_chat_id, formatted)
            if result.sent:
                record.delivery_status = DeliveryStatus.SENT.value
                record.sent_at = utc_now()
                record.external_message_id = result.external_message_id
            elif result.disabled:
                record.delivery_status = DeliveryStatus.SKIPPED_DISABLED.value
                record.error_message = result.error_message
            else:
                record.delivery_status = DeliveryStatus.FAILED.value
                record.error_message = result.error_message
                logger.warning(
                    "Telegram notification id=%s failed: %s",
                    record.id,
                    result.error_message,
                )
        else:
            record.delivery_status = DeliveryStatus.SENT.value
            record.sent_at = utc_now()
            if channel_str == NotificationChannel.WEBSOCKET.value:
                ws_manager.broadcast_sync(
                    event_type=notif_type_str,
                    data={
                        "notification_id": record.id,
                        "title": title,
                        "message": message,
                        "payload": payload or {},
                    },
                    channel="notifications",
                )

        if commit:
            db.commit()
            db.refresh(record)
        return record

    def notify_verified_partners(
        self,
        db: Session,
        *,
        title: str,
        message: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> List[Notification]:
        """Alert all active, verified, opted-in donation partners."""
        partners = db.scalars(
            select(DonationPartner).where(
                DonationPartner.is_verified.is_(True),
                DonationPartner.is_active.is_(True),
                DonationPartner.notification_opt_in.is_(True),
            )
        ).all()

        created: List[Notification] = []
        for partner in partners:
            channel = (
                NotificationChannel.TELEGRAM
                if partner.telegram_chat_id and self.telegram_client.enabled
                else NotificationChannel.IN_APP
            )
            notif = self.send_notification(
                db,
                notification_type=NotificationType.DONATION_PARTNER_ALERT,
                channel=channel,
                recipient_partner_id=partner.id,
                recipient_user_id=partner.user_id,
                title=title,
                message=message,
                payload=payload,
                commit=False,
            )
            created.append(notif)
        db.commit()
        return created
