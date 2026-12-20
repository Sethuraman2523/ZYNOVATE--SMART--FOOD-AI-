"""APScheduler background worker for automated expiry and safe-cutoff checks."""

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.database.connection import SessionLocal
from app.models.batch import Batch, BatchStatus
from app.models.notification import NotificationChannel, NotificationType
from app.services.notification_service import NotificationService
from app.utils.datetime_utils import ensure_utc, remaining_hours, utc_now
from app.websocket.manager import ws_manager

logger = get_logger(__name__)

_scheduler: BackgroundScheduler | None = None


def run_expiry_and_cutoff_scan(db: Session) -> dict:
    """Scan open batches, update statuses, persist alerts, and emit WebSocket updates."""
    now = utc_now()
    notifier = NotificationService()
    batches = db.scalars(
        select(Batch).where(
            Batch.remaining_quantity > 0,
            Batch.status.notin_(
                [BatchStatus.DEPLETED.value, BatchStatus.RECALLED.value, BatchStatus.UNSAFE.value]
            ),
        )
    ).all()

    expired_count = 0
    cutoff_count = 0
    near_expiry_count = 0

    for batch in batches:
        expires_at = ensure_utc(batch.expires_at)
        cutoff_at = ensure_utc(batch.safe_selling_cutoff_at)
        hrs_left = remaining_hours(expires_at, now)

        if now >= expires_at:
            if batch.status != BatchStatus.EXPIRED.value:
                batch.status = BatchStatus.EXPIRED.value
                batch.last_expiry_alert_at = now
                expired_count += 1
                notifier.send_notification(
                    db,
                    notification_type=NotificationType.SAFETY_ALERT,
                    channel=NotificationChannel.IN_APP,
                    title=f"Batch Expired: {batch.batch_code}",
                    message=f"Batch {batch.batch_code} expired and is blocked from sale and donation.",
                    payload={"batch_id": batch.id, "batch_code": batch.batch_code},
                    commit=False,
                )
                ws_manager.broadcast_sync(
                    event_type="batch.expired",
                    data={
                        "batch_id": batch.id,
                        "batch_code": batch.batch_code,
                        "product_id": batch.product_id,
                    },
                    channel="batches",
                )
        elif now >= cutoff_at:
            if batch.status != BatchStatus.CUTOFF_REACHED.value:
                batch.status = BatchStatus.CUTOFF_REACHED.value
                batch.last_cutoff_alert_at = now
                cutoff_count += 1
                notifier.send_notification(
                    db,
                    notification_type=NotificationType.NEAR_EXPIRY,
                    channel=NotificationChannel.IN_APP,
                    title=f"Safe Selling Cutoff Reached: {batch.batch_code}",
                    message=(
                        f"Batch {batch.batch_code} reached safe selling cutoff. "
                        "Evaluate remaining stock for verified donation before expiry."
                    ),
                    payload={"batch_id": batch.id, "batch_code": batch.batch_code},
                    commit=False,
                )
                ws_manager.broadcast_sync(
                    event_type="batch.approaching_cutoff",
                    data={
                        "batch_id": batch.id,
                        "batch_code": batch.batch_code,
                        "product_id": batch.product_id,
                        "remaining_hours_to_expiry": hrs_left,
                    },
                    channel="batches",
                )
        elif hrs_left <= float(settings.NEAR_EXPIRY_WINDOW_HOURS):
            if batch.status == BatchStatus.ACTIVE.value:
                batch.status = BatchStatus.NEAR_EXPIRY.value
                near_expiry_count += 1
                ws_manager.broadcast_sync(
                    event_type="batch.approaching_cutoff",
                    data={
                        "batch_id": batch.id,
                        "batch_code": batch.batch_code,
                        "product_id": batch.product_id,
                        "remaining_hours_to_expiry": hrs_left,
                    },
                    channel="batches",
                )

    db.commit()
    return {
        "expired_updated": expired_count,
        "cutoff_updated": cutoff_count,
        "near_expiry_updated": near_expiry_count,
    }


def _scheduled_job() -> None:
    db = SessionLocal()
    try:
        summary = run_expiry_and_cutoff_scan(db)
        if any(summary.values()):
            logger.info("Scheduled expiry scan completed: %s", summary)
    except Exception as exc:
        logger.exception("Scheduled expiry scan failed: %s", exc)
    finally:
        db.close()


def start_scheduler() -> None:
    """Start background APScheduler worker once if enabled."""
    global _scheduler
    if not settings.SCHEDULER_ENABLED:
        logger.info("Background scheduler disabled by configuration.")
        return
    if _scheduler is not None and _scheduler.running:
        return

    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(
        _scheduled_job,
        trigger="interval",
        seconds=settings.EXPIRY_CHECK_INTERVAL_SECONDS,
        id="batch_expiry_and_cutoff_check",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    _scheduler.start()
    logger.info(
        "Started expiry & cutoff scheduler (interval=%ss)",
        settings.EXPIRY_CHECK_INTERVAL_SECONDS,
    )


def shutdown_scheduler() -> None:
    """Stop scheduler cleanly on application shutdown."""
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("Background scheduler stopped.")
    _scheduler = None
