"""
Expiry time calculation and food safety validation module.

Food safety always takes absolute priority over revenue optimization.
Products that are expired or have passed (reached) the safe selling cutoff
window must never be recommended for sale.
"""

from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, Optional, Union

from .config import (
    DEFAULT_SAFE_CUTOFF_HOURS,
    NEAR_EXPIRY_HOURS,
    SAFETY_STATUS_EXPIRED,
    SAFETY_STATUS_SAFE,
    SAFETY_STATUS_UNSAFE,
)


DateTimeLike = Union[datetime, date, str]


def parse_expiry_datetime(expiry_input: DateTimeLike, field_name: str = "expiry_datetime") -> datetime:
    """
    Parse an expiry date/time value into a Python datetime object.

    Supported formats:
    - datetime object
    - date object (treated as end of that day: 23:59:59)
    - ISO 8601 string (e.g., "2026-12-21T18:30:00", "2026-12-21T18:30:00Z")
    - Standard string "YYYY-MM-DD HH:MM:SS" or "YYYY-MM-DD HH:MM"
    - Date-only string "YYYY-MM-DD" (treated as 23:59:59 on that date)
    """
    if isinstance(expiry_input, datetime):
        return expiry_input

    if isinstance(expiry_input, date):
        return datetime.combine(expiry_input, time(23, 59, 59))

    if not isinstance(expiry_input, str) or not expiry_input.strip():
        raise ValueError(
            "{} must be a valid datetime, date, or non-empty date/time string.".format(field_name)
        )

    raw = expiry_input.strip()

    # Handle trailing 'Z' (UTC) for Python 3.9 compatibility.
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"

    # Try ISO 8601 parsing first.
    try:
        parsed = datetime.fromisoformat(raw)
        # If the string was date-only (e.g. "2026-12-21"), treat as end of day.
        if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
            return datetime.combine(parsed.date(), time(23, 59, 59))
        return parsed
    except ValueError:
        pass

    # Fallback formats for convenience.
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d-%m-%Y %H:%M:%S", "%d-%m-%Y %H:%M"):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue

    raise ValueError(
        "Invalid {} format: '{}'. Use 'YYYY-MM-DD HH:MM:SS' or ISO 8601 format.".format(
            field_name, expiry_input
        )
    )


def _align_timezones(expiry_dt: datetime, current_dt: datetime):
    """
    Ensure both datetimes can be safely subtracted (both aware or both naive).
    """
    expiry_aware = expiry_dt.tzinfo is not None and expiry_dt.tzinfo.utcoffset(expiry_dt) is not None
    current_aware = current_dt.tzinfo is not None and current_dt.tzinfo.utcoffset(current_dt) is not None

    if expiry_aware and not current_aware:
        current_dt = current_dt.replace(tzinfo=timezone.utc)
    elif current_aware and not expiry_aware:
        expiry_dt = expiry_dt.replace(tzinfo=timezone.utc)

    return expiry_dt, current_dt


def format_remaining_time(remaining_seconds: float) -> str:
    """
    Convert remaining seconds into a beginner-friendly, readable text label.
    """
    is_expired = remaining_seconds <= 0
    total_seconds = int(abs(round(remaining_seconds)))

    days, remainder = divmod(total_seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, seconds = divmod(remainder, 60)

    parts = []
    if days > 0:
        parts.append("{}d".format(days))
    if hours > 0 or days > 0:
        parts.append("{}h".format(hours))
    if minutes > 0 or (days == 0 and hours == 0 and seconds == 0):
        parts.append("{}m".format(minutes))
    elif days == 0 and hours == 0 and seconds > 0:
        parts.append("{}s".format(seconds))

    duration_text = " ".join(parts)

    if is_expired:
        if total_seconds == 0:
            return "Expired (0m remaining)"
        return "Expired ({} ago)".format(duration_text)
    return duration_text


def calculate_remaining_time(
    expiry_datetime: DateTimeLike,
    current_time: Optional[DateTimeLike] = None,
) -> Dict[str, Any]:
    """
    Calculate the remaining time from current_time until expiry_datetime.
    """
    expiry_dt = parse_expiry_datetime(expiry_datetime, field_name="expiry_datetime")
    now_dt = (
        datetime.now()
        if current_time is None
        else parse_expiry_datetime(current_time, field_name="current_time")
    )

    expiry_dt, now_dt = _align_timezones(expiry_dt, now_dt)
    remaining_seconds = (expiry_dt - now_dt).total_seconds()
    remaining_hours = remaining_seconds / 3600.0

    return {
        "expiry_datetime": expiry_dt,
        "current_time": now_dt,
        "remaining_seconds": remaining_seconds,
        "remaining_hours": round(remaining_hours, 2),
        "remaining_time_text": format_remaining_time(remaining_seconds),
        "is_expired": remaining_seconds <= 0,
    }


def format_safe_selling_time(remaining_safe_seconds: float) -> str:
    """
    Convert remaining seconds until the safe selling cutoff into a readable label.
    """
    total_seconds = int(abs(round(remaining_safe_seconds)))
    days, remainder = divmod(total_seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, seconds = divmod(remainder, 60)

    parts = []
    if days > 0:
        parts.append("{}d".format(days))
    if hours > 0 or days > 0:
        parts.append("{}h".format(hours))
    if minutes > 0 or (days == 0 and hours == 0 and seconds == 0):
        parts.append("{}m".format(minutes))
    elif days == 0 and hours == 0 and seconds > 0:
        parts.append("{}s".format(seconds))

    duration_text = " ".join(parts)

    if remaining_safe_seconds > 0:
        return duration_text
    if total_seconds == 0:
        return "Cutoff reached (0m remaining)"
    return "Cutoff passed ({} ago)".format(duration_text)


def calculate_time_until_safe_cutoff(
    expiry_datetime: DateTimeLike,
    safe_cutoff_hours: float = DEFAULT_SAFE_CUTOFF_HOURS,
    current_time: Optional[DateTimeLike] = None,
) -> Dict[str, Any]:
    """
    Calculate the safe selling cutoff timestamp and remaining safe selling time
    using the product expiry time and configured safety cutoff window.

    Formula:
        safe_cutoff_datetime = expiry_datetime - timedelta(hours=safe_cutoff_hours)
        remaining_safe_seconds = (safe_cutoff_datetime - current_time).total_seconds()
    """
    if isinstance(safe_cutoff_hours, bool) or not isinstance(safe_cutoff_hours, (int, float)):
        raise ValueError("safe_cutoff_hours must be a non-negative number.")
    if safe_cutoff_hours < 0:
        raise ValueError("safe_cutoff_hours cannot be negative.")

    time_info = calculate_remaining_time(expiry_datetime, current_time=current_time)
    cutoff_dt = time_info["expiry_datetime"] - timedelta(hours=float(safe_cutoff_hours))
    remaining_safe_seconds = (cutoff_dt - time_info["current_time"]).total_seconds()
    remaining_safe_hours = remaining_safe_seconds / 3600.0

    return {
        "expiry_datetime": time_info["expiry_datetime"],
        "current_time": time_info["current_time"],
        "safe_cutoff_datetime": cutoff_dt,
        "safe_cutoff_hours": float(safe_cutoff_hours),
        "remaining_seconds": time_info["remaining_seconds"],
        "remaining_hours": time_info["remaining_hours"],
        "remaining_time_text": time_info["remaining_time_text"],
        "remaining_safe_selling_seconds": remaining_safe_seconds,
        "remaining_safe_selling_hours": round(remaining_safe_hours, 2),
        "remaining_safe_selling_time": format_safe_selling_time(remaining_safe_seconds),
        "is_expired": time_info["is_expired"],
        "is_past_safe_cutoff": remaining_safe_seconds <= 0,
    }


def validate_food_safety(
    expiry_datetime: DateTimeLike,
    safe_cutoff_hours: float = DEFAULT_SAFE_CUTOFF_HOURS,
    current_time: Optional[DateTimeLike] = None,
) -> Dict[str, Any]:
    """
    Validate whether a food product is safe to sell based on its expiry time
    and configured safe selling cutoff window.

    Safety rules:
    1. If remaining time <= 0 seconds -> EXPIRED (blocked from sale).
    2. If remaining hours <= safe_cutoff_hours -> UNSAFE (blocked from sale).
       Using <= ensures products right at the cutoff boundary are not sold.
    3. Otherwise -> SAFE (allowed for pricing and sale).
    """
    cutoff_info = calculate_time_until_safe_cutoff(
        expiry_datetime=expiry_datetime,
        safe_cutoff_hours=safe_cutoff_hours,
        current_time=current_time,
    )
    remaining_seconds = cutoff_info["remaining_seconds"]
    remaining_hours_exact = remaining_seconds / 3600.0
    remaining_time_text = cutoff_info["remaining_time_text"]
    safe_time_text = cutoff_info["remaining_safe_selling_time"]

    if remaining_seconds <= 0:
        status = SAFETY_STATUS_EXPIRED
        is_safe = False
        reason = (
            "Product is EXPIRED ({}). Blocked from sale for food safety; "
            "pricing optimization is skipped."
        ).format(remaining_time_text)
    elif cutoff_info["is_past_safe_cutoff"]:
        status = SAFETY_STATUS_UNSAFE
        is_safe = False
        reason = (
            "Product has reached/passed the safe selling cutoff "
            "({:.2f}h remaining <= {:.2f}h cutoff; {}). Blocked from sale for food safety."
        ).format(remaining_hours_exact, float(safe_cutoff_hours), safe_time_text)
    else:
        status = SAFETY_STATUS_SAFE
        is_safe = True
        if remaining_hours_exact <= NEAR_EXPIRY_HOURS:
            reason = (
                "Product is SAFE to sell ({} until expiry, {} remaining until {:.2f}h safety cutoff), "
                "but approaching expiry (within {:.0f}h window)."
            ).format(remaining_time_text, safe_time_text, float(safe_cutoff_hours), NEAR_EXPIRY_HOURS)
        else:
            reason = (
                "Product is SAFE to sell ({} until expiry, {} remaining until {:.2f}h safety cutoff)."
            ).format(remaining_time_text, safe_time_text, float(safe_cutoff_hours))

    return {
        "food_safety_status": status,
        "is_safe_to_sell": is_safe,
        "remaining_seconds": remaining_seconds,
        "remaining_hours": cutoff_info["remaining_hours"],
        "remaining_time": remaining_time_text,
        "safe_cutoff_datetime": cutoff_info["safe_cutoff_datetime"].isoformat(sep=" "),
        "remaining_safe_selling_seconds": cutoff_info["remaining_safe_selling_seconds"],
        "remaining_safe_selling_hours": cutoff_info["remaining_safe_selling_hours"],
        "remaining_safe_selling_time": safe_time_text,
        "safe_cutoff_hours": cutoff_info["safe_cutoff_hours"],
        "safety_reason": reason,
    }

