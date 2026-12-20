"""Timezone-aware datetime helpers."""

from datetime import datetime, timezone


def utc_now() -> datetime:
    """Return current UTC datetime (timezone-aware)."""
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    """Normalize naive or aware datetime to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def remaining_hours(target: datetime, reference: datetime | None = None) -> float:
    """Compute remaining hours from reference (defaults to now UTC) to target."""
    ref = ensure_utc(reference) if reference else utc_now()
    tgt = ensure_utc(target)
    return round((tgt - ref).total_seconds() / 3600.0, 2)


def remaining_minutes(target: datetime, reference: datetime | None = None) -> float:
    """Compute remaining minutes from reference (defaults to now UTC) to target."""
    ref = ensure_utc(reference) if reference else utc_now()
    tgt = ensure_utc(target)
    return round((tgt - ref).total_seconds() / 60.0, 2)
