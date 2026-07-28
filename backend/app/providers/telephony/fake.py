"""Development/test masked-calling provider — no network, deterministic numbers.

Mirrors :class:`~app.providers.sms.fake.FakeSmsSender`: it stands up a plausible
proxy session so the whole call flow (authorization, session reuse, teardown, the
number the client dials) is exercised offline, without a telephony account. The
"masked" number is a fixed non-routable placeholder in a reserved test range, so
nothing is ever actually dialled in dev.
"""
from __future__ import annotations

import uuid

from app.core.logging import get_logger
from app.providers.telephony.base import ProxyParticipant, ProxySession

logger = get_logger(__name__)

# A single fixed placeholder in the North-American 555 range reserved for
# fictitious use — it never routes to a real phone.
_FAKE_PROXY = "+18005550100"


class FakeCallProvider:
    """No-network provider. Both legs share one fake masked number."""

    async def create_session(
        self, *, reference: str, party_a: str, party_b: str, ttl_s: int
    ) -> ProxySession:
        session_id = f"fake-{uuid.uuid4().hex}"
        logger.info(
            "fake_call_session_create",
            reference=reference,
            session_id=session_id,
            ttl_s=ttl_s,
        )
        return ProxySession(
            session_id=session_id,
            participants=(
                ProxyParticipant(phone=party_a, proxy_number=_FAKE_PROXY),
                ProxyParticipant(phone=party_b, proxy_number=_FAKE_PROXY),
            ),
        )

    async def end_session(self, session_id: str) -> None:
        logger.info("fake_call_session_end", session_id=session_id)
