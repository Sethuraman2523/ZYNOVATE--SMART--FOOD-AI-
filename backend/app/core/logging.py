"""Structured logging configuration."""

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any, Dict

from app.core.config import settings


class JsonFormatter(logging.Formatter):
    """Render log records as single-line JSON without leaking secrets."""

    REDACTED_KEYS = {"password", "hashed_password", "token", "access_token", "authorization", "bot_token", "api_key", "secret"}

    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        extra = getattr(record, "extra_data", None)
        if isinstance(extra, dict):
            payload["context"] = self._sanitize(extra)
        return json.dumps(payload, default=str)

    def _sanitize(self, data: Dict[str, Any]) -> Dict[str, Any]:
        cleaned: Dict[str, Any] = {}
        for key, value in data.items():
            if any(secret in key.lower() for secret in self.REDACTED_KEYS):
                cleaned[key] = "***REDACTED***"
            elif isinstance(value, dict):
                cleaned[key] = self._sanitize(value)
            else:
                cleaned[key] = value
        return cleaned


def configure_logging() -> None:
    """Configure root and application loggers once at startup."""
    root_logger = logging.getLogger()
    level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
    root_logger.setLevel(level)

    handler = logging.StreamHandler(sys.stdout)
    if settings.LOG_FORMAT.lower() == "json":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
        )

    root_logger.handlers.clear()
    root_logger.addHandler(handler)

    # Reduce noisy third-party logs
    logging.getLogger("uvicorn.access").setLevel(logging.INFO)
    logging.getLogger("apscheduler").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Return a named logger."""
    return logging.getLogger(name)
