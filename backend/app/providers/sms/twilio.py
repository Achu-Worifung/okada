"""Twilio Verify implementation of :class:`SmsVerifier`."""
from __future__ import annotations

import httpx

from app.core.exceptions import ProviderError
from app.core.logging import get_logger

logger = get_logger(__name__)

_API_ROOT = "https://verify.twilio.com/v2/Services"
_MESSAGES_ROOT = "https://api.twilio.com/2010-04-01/Accounts"


class TwilioSmsSender:
    """Sends plain SMS via the Twilio Programmable Messages REST API."""

    def __init__(self, account_sid: str, auth_token: str, from_number: str) -> None:
        self._account_sid = account_sid
        self._auth = (account_sid, auth_token)
        self._from = from_number

    async def send(
        self, phone: str, message: str, *, essential: bool = True
    ) -> None:
        url = f"{_MESSAGES_ROOT}/{self._account_sid}/Messages.json"
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(
                    url,
                    data={"To": phone, "From": self._from, "Body": message},
                    auth=self._auth,
                )
                response.raise_for_status()
        except httpx.HTTPError as exc:
            logger.error("twilio_sms_error", error=str(exc))
            raise ProviderError("SMS provider request failed.") from exc


class TwilioSmsVerifier:
    """Uses the Twilio Verify REST API (no SDK dependency, just httpx)."""

    def __init__(self, account_sid: str, auth_token: str, verify_service_sid: str) -> None:
        self._auth = (account_sid, auth_token)
        self._service_sid = verify_service_sid

    async def send_code(self, phone: str) -> None:
        url = f"{_API_ROOT}/{self._service_sid}/Verifications"
        await self._post(url, {"To": phone, "Channel": "sms"})

    async def check_code(self, phone: str, code: str) -> bool:
        url = f"{_API_ROOT}/{self._service_sid}/VerificationCheck"
        data = await self._post(url, {"To": phone, "Code": code})
        return data.get("status") == "approved"

    async def _post(self, url: str, data: dict[str, str]) -> dict:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(url, data=data, auth=self._auth)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as exc:
            logger.error("twilio_error", url=url, error=str(exc))
            raise ProviderError("SMS provider request failed.") from exc
