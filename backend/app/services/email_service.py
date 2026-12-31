"""Daily briefing email delivery via the Resend API."""

from __future__ import annotations

import logging
from collections.abc import Sequence

import httpx

from app.core.config import Settings, settings

logger = logging.getLogger(__name__)


class EmailError(RuntimeError):
    """Raised when email delivery fails."""


class EmailService:
    def __init__(self, config: Settings = settings) -> None:
        self.config = config

    @property
    def is_enabled(self) -> bool:
        return (
            self.config.email_enabled
            and bool(self.config.resend_api_key.get_secret_value())
        )

    async def send_briefing(
        self,
        recipients: Sequence[str],
        subject: str,
        html_body: str,
        text_body: str | None = None,
    ) -> dict[str, object]:
        """Send the daily editorial briefing.

        Returns ``{"provider_message_id": ..., "recipients": [...]}``.
        Raises ``EmailError`` when the provider rejects the request.
        """

        if not self.is_enabled:
            raise EmailError(
                "Email delivery is not enabled; set EMAIL_ENABLED=true and RESEND_API_KEY"
            )

        payload = {
            "from": self.config.email_from,
            "to": list(recipients),
            "subject": subject,
            "html": html_body,
        }
        if text_body:
            payload["text"] = text_body

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {self.config.resend_api_key.get_secret_value()}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        message_id = data.get("id")
        logger.info("Briefing email sent to %s (message id: %s)", recipients, message_id)
        return {"provider_message_id": message_id, "recipients": list(recipients)}


def default_email_service() -> EmailService:
    return EmailService()
