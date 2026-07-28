"""Masked-calling provider interface.

A *proxy session* links two real phone numbers through temporary masked numbers
for the life of a trip: each party dials the masked number and is bridged to the
other, and neither ever sees the other's real number. The calls module depends on
this small :class:`CallProvider` protocol, not on Twilio — in production it's a
:class:`~app.providers.telephony.twilio.TwilioProxyProvider`, and without live
providers configured (dev/tests) it's a
:class:`~app.providers.telephony.fake.FakeCallProvider`.

Implementations must be side-effect free on construction so they can be swapped
purely by configuration, exactly like the SMS and geo providers.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ProxyParticipant:
    """One leg of a masked session: a real number and the masked number that
    *this* participant dials (or texts) to reach the other party.

    ``phone`` never leaves the backend — only ``proxy_number`` is handed to a
    client, and only ever to the participant it belongs to.
    """

    phone: str
    proxy_number: str


@dataclass(frozen=True, slots=True)
class ProxySession:
    """A live masked bridge between exactly two participants."""

    session_id: str
    participants: tuple[ProxyParticipant, ...]

    def proxy_for(self, phone: str) -> str | None:
        """The masked number ``phone`` should dial to reach the other party."""
        for participant in self.participants:
            if participant.phone == phone:
                return participant.proxy_number
        return None


class CallProvider(Protocol):
    """Creates and tears down masked (proxy) call sessions between two numbers."""

    async def create_session(
        self, *, reference: str, party_a: str, party_b: str, ttl_s: int
    ) -> ProxySession:
        """Open a masked session bridging ``party_a`` and ``party_b`` (both E.164).

        ``reference`` is an opaque, human-readable tag (e.g. the delivery id) the
        provider may use to name the session; ``ttl_s`` is how long the masking
        should live before the provider auto-expires it (a backstop — the trip
        lifecycle tears the session down explicitly on completion).
        """
        ...

    async def end_session(self, session_id: str) -> None:
        """Deactivate a session so its masked numbers stop bridging. Idempotent."""
        ...
