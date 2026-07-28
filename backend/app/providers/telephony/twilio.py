"""Twilio Proxy implementation of :class:`CallProvider`.

Uses the Twilio Proxy REST API (no SDK dependency, just httpx, exactly like
:mod:`app.providers.sms.twilio`). A Proxy *Session* is created under a
pre-provisioned Proxy *Service*, then the two real numbers are added as
Participants; Twilio assigns each Participant a ``proxy_identifier`` — the masked
number that participant dials to reach the other. We hand each client only its
own participant's proxy number, so real numbers never leave the backend.
"""
from __future__ import annotations

import httpx

from app.core.exceptions import ProviderError
from app.core.logging import get_logger
from app.providers.telephony.base import ProxyParticipant, ProxySession

logger = get_logger(__name__)

_PROXY_ROOT = "https://proxy.twilio.com/v1/Services"


class TwilioProxyProvider:
    """Masked calling via Twilio Proxy Sessions + Participants."""

    def __init__(self, account_sid: str, auth_token: str, proxy_service_sid: str) -> None:
        self._auth = (account_sid, auth_token)
        self._service_sid = proxy_service_sid

    async def create_session(
        self, *, reference: str, party_a: str, party_b: str, ttl_s: int
    ) -> ProxySession:
        base = f"{_PROXY_ROOT}/{self._service_sid}/Sessions"
        async with httpx.AsyncClient(timeout=10) as client:
            session = await self._post(
                client,
                base,
                # Voice + SMS so an unanswered call can fall back to a text on the
                # same masked pair. Ttl is a backstop; the trip closes it sooner.
                {"Mode": "voice-and-message", "Ttl": str(ttl_s)},
            )
            session_sid = session["sid"]
            participants_url = f"{base}/{session_sid}/Participants"
            participants: list[ProxyParticipant] = []
            for phone in (party_a, party_b):
                data = await self._post(client, participants_url, {"Identifier": phone})
                proxy_number = data.get("proxy_identifier")
                if not proxy_number:
                    # No masked number was assigned — tear the half-built session
                    # down rather than leak a session that can't actually bridge.
                    await self.end_session(session_sid)
                    raise ProviderError("Telephony provider returned no proxy number.")
                participants.append(
                    ProxyParticipant(phone=phone, proxy_number=proxy_number)
                )
        return ProxySession(session_id=session_sid, participants=tuple(participants))

    async def end_session(self, session_id: str) -> None:
        url = f"{_PROXY_ROOT}/{self._service_sid}/Sessions/{session_id}"
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                # Closing (not deleting) preserves the session for dispute review
                # in the Twilio console while stopping the masking immediately.
                response = await client.post(url, data={"Status": "closed"}, auth=self._auth)
                response.raise_for_status()
        except httpx.HTTPError as exc:
            # Teardown is best-effort — a session already closed/expired 404s, and
            # the backstop Ttl guarantees it lapses regardless.
            logger.warning("twilio_proxy_end_error", session_id=session_id, error=str(exc))

    async def _post(
        self, client: httpx.AsyncClient, url: str, data: dict[str, str]
    ) -> dict:
        try:
            response = await client.post(url, data=data, auth=self._auth)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as exc:
            logger.error("twilio_proxy_error", url=url, error=str(exc))
            raise ProviderError("Telephony provider request failed.") from exc
