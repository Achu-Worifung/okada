"""Resend implementation of :class:`EmailSender` (REST, no SDK — just httpx).

Same shape as the Twilio provider next door: one POST, raise
:class:`ProviderError` on anything that isn't a 2xx, and never leak the API key
into a log line.
"""
from __future__ import annotations

import httpx

from app.core.exceptions import ProviderError
from app.core.logging import get_logger
from app.providers.email.base import EmailMessage

logger = get_logger(__name__)

_API_URL = "https://api.resend.com/emails"


class ResendEmailSender:
    def __init__(
        self,
        *,
        api_key: str,
        from_address: str,
        reply_to: str | None = None,
        timeout_s: float = 10.0,
    ) -> None:
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._from = from_address
        self._reply_to = reply_to
        self._timeout = timeout_s

    async def send(self, message: EmailMessage) -> None:
        payload: dict[str, object] = {
            "from": self._from,
            "to": [message.to],
            "subject": message.subject,
            "html": message.html,
            "text": message.text,
        }
        if self._reply_to:
            payload["reply_to"] = self._reply_to

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(
                    _API_URL, json=payload, headers=self._headers
                )
                response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            # Resend answers a rejection with a JSON body naming the reason
            # (unverified domain, invalid recipient). That is the one thing worth
            # having in the log when nothing arrives.
            logger.error(
                "resend_error",
                status=exc.response.status_code,
                detail=exc.response.text[:500],
            )
            raise ProviderError("Email provider request failed.") from exc
        except httpx.HTTPError as exc:
            logger.error("resend_error", error=str(exc))
            raise ProviderError("Email provider request failed.") from exc
