"""Arkesel — SMS through a Ghanaian aggregator instead of Twilio.

**This file is the answer to risk C1**, and the size of it is worth stating
plainly. Twilio charges roughly $0.147 to text a Ghanaian number. Arkesel
charges GHS 0.0219–0.031, which at ~11.3 GHS/USD is about **$0.002** — some 65×
cheaper for the same message to the same handset. Two SMS per delivery is the
difference between $0.29 and $0.004, against $0.05–0.15 of revenue. Every plan
in the pivot lost money on every dispatch until this existed.

It is a third implementation of the two Protocols in
:mod:`app.providers.sms.base`, so no call site changes. Twilio stays in the tree
for non-Ghanaian numbers and as a failover; it simply stops being the default.

    POST https://sms.arkesel.com/api/v2/sms/send
    api-key: <key>
    {"sender": "<=11 chars>", "message": "...", "recipients": ["+233..."]}
    -> {"code": "ok", "message": "Successfully Send", "balance": 17706, ...}
"""
from __future__ import annotations

import secrets

import httpx

from app.core.exceptions import ProviderError
from app.core.logging import get_logger
from app.providers.sms.otp_store import OtpCodeStore

logger = get_logger(__name__)

_SEND_URL = "https://sms.arkesel.com/api/v2/sms/send"

#: Mobile networks cap a Ghanaian alphanumeric sender ID at 11 characters, and
#: reject anything resembling a bank or a network. Enforced here rather than
#: left to the API so a fleet finds out at configuration time, not at 2am when
#: a recipient's handover code silently fails to send.
SENDER_ID_MAX = 11

#: Arkesel's own failure codes, mapped to what a human should do about them.
#: Kept distinct deliberately: "you have run out of credit" and "the networks
#: rejected your brand name" are different problems for a fleet, and collapsing
#: both into "SMS failed" is how a support ticket takes three days.
_CODE_REASONS = {
    "1003": "sender_id_blocked",
    "1004": "gateway_not_active",
    "1007": "insufficient_balance",
    "1008": "insufficient_balance",
}


class ArkeselSmsSender:
    """Plain SMS — the recipient's tracking link and handover PIN."""

    def __init__(self, api_key: str, sender_id: str) -> None:
        self._api_key = api_key
        # Truncated rather than rejected: a sender ID is cosmetic, and refusing
        # to text somebody about a real delivery because their brand name is
        # twelve characters would be the wrong trade.
        self._sender = sender_id[:SENDER_ID_MAX]

    async def send(
        self, phone: str, message: str, *, essential: bool = True
    ) -> None:
        payload = {
            "sender": self._sender,
            "message": message,
            "recipients": [phone],
        }
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(
                    _SEND_URL, json=payload, headers={"api-key": self._api_key}
                )
        except httpx.HTTPError as exc:
            logger.error("arkesel_sms_error", error=str(exc))
            raise ProviderError("SMS provider request failed.") from exc
        _raise_for_result(response, "arkesel_sms_error")


class ArkeselSmsVerifier:
    """Login OTP, with the codes minted here rather than by the provider.

    Twilio Verify owns its codes: you ask it to send one and later ask it
    whether a given code was right. Arkesel is a plain SMS pipe and has no such
    concept, so this mints, stores and checks its own — which is a real change
    to the login path and not merely a swapped vendor.

    Codes live in Redis under a short TTL, single-use, and are compared in
    constant time. Keeping Twilio Verify instead would have meant paying Twilio
    Ghana rates on every login, which is the cost this whole slice exists to
    remove.
    """

    def __init__(
        self,
        api_key: str,
        sender_id: str,
        *,
        code_store: OtpCodeStore,
        # Names nobody, on purpose.
        #
        # This was "Your {app} code is {code}" with ``app_name`` defaulting to
        # our own — so a rider signing in to *their fleet's* white-labelled app
        # got a code from a company they have never heard of. Naming the fleet
        # instead would be better still, and needs the tenant: the fleet code is
        # known by then (Slice 4's ``POST /auth/otp/request`` takes one), but
        # this factory is built from raw settings with no session. Until that is
        # threaded through, saying nothing is correct for every fleet, which
        # naming ourselves never was.
        message: str = "Your login code is {code}. It expires in 5 minutes.",
    ) -> None:
        self._sender = ArkeselSmsSender(api_key, sender_id)
        self._codes = code_store
        self._message = message

    async def send_code(self, phone: str) -> None:
        code = f"{secrets.randbelow(1_000_000):06d}"
        await self._codes.put(phone, code)
        await self._sender.send(phone, self._message.format(code=code))

    async def check_code(self, phone: str, code: str) -> bool:
        return await self._codes.spend(phone, code)


def _raise_for_result(response: httpx.Response, event: str) -> None:
    """Turn Arkesel's answer into either silence or a named failure.

    A 200 is not success on its own — the body carries the verdict — so both the
    status and the ``code`` field are checked.
    """
    body: dict = {}
    try:
        body = response.json()
    except ValueError:
        body = {}

    code = str(body.get("code", ""))
    if response.is_success and code in ("ok", "2000", ""):
        # ``balance`` is the account's remaining credit, returned on every send.
        # Logged because it is the cheapest possible early warning that a fleet
        # on its own credentials is about to stop being able to text anybody.
        logger.info(event.replace("_error", "_sent"), balance=body.get("balance"))
        return

    reason = _CODE_REASONS.get(code, "provider_rejected")
    logger.error(
        event,
        status=response.status_code,
        code=code or None,
        reason=reason,
        message=body.get("message"),
    )
    raise ProviderError("SMS provider request failed.", details={"reason": reason})
