"""Telegram Bot API client driven strictly by environment variables.

Never exposes bot tokens in logs or API responses.
"""

from dataclasses import dataclass
from typing import Optional

import httpx

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class TelegramSendResult:
    """Outcome of a single Telegram send attempt."""

    sent: bool
    disabled: bool = False
    external_message_id: Optional[str] = None
    error_message: Optional[str] = None


class TelegramClient:
    """Safe wrapper around Telegram Bot sendMessage API."""

    def __init__(
        self,
        enabled: bool | None = None,
        bot_token: str | None = None,
        api_base_url: str | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        self.enabled = settings.TELEGRAM_ENABLED if enabled is None else enabled
        self.bot_token = bot_token if bot_token is not None else settings.TELEGRAM_BOT_TOKEN
        self.api_base_url = (
            api_base_url if api_base_url is not None else settings.TELEGRAM_API_BASE_URL
        ).rstrip("/")
        self.timeout_seconds = timeout_seconds or settings.TELEGRAM_TIMEOUT_SECONDS

    def send_message(self, chat_id: str, text: str) -> TelegramSendResult:
        """Send a plain-text message to a Telegram chat ID."""
        if not self.enabled or not self.bot_token:
            return TelegramSendResult(
                sent=False,
                disabled=True,
                error_message="Telegram notifications are disabled or bot token is not configured.",
            )

        if not chat_id:
            return TelegramSendResult(
                sent=False,
                error_message="Missing recipient Telegram chat ID.",
            )

        url = f"{self.api_base_url}/bot{self.bot_token}/sendMessage"
        payload = {"chat_id": chat_id, "text": text}

        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                response = client.post(url, json=payload)
        except httpx.TimeoutException:
            logger.error("Telegram API request timed out for chat_id=%s", chat_id)
            return TelegramSendResult(sent=False, error_message="Telegram API request timed out.")
        except httpx.RequestError:
            logger.error("Telegram API connection error for chat_id=%s", chat_id)
            return TelegramSendResult(sent=False, error_message="Telegram API could not be reached.")

        if response.status_code != 200:
            # Never include URL or token in error message
            logger.warning("Telegram API returned HTTP %s", response.status_code)
            return TelegramSendResult(
                sent=False,
                error_message=f"Telegram API returned HTTP {response.status_code}.",
            )

        try:
            data = response.json()
            if not data.get("ok"):
                return TelegramSendResult(
                    sent=False,
                    error_message=str(data.get("description", "Telegram rejected message.")),
                )
            message_id = data.get("result", {}).get("message_id")
            return TelegramSendResult(
                sent=True,
                external_message_id=str(message_id) if message_id is not None else None,
            )
        except ValueError:
            return TelegramSendResult(sent=False, error_message="Invalid JSON from Telegram API.")
