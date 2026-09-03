"""An SMS sender that counts what it spends, and stops when told to.

A decorator rather than changes inside each provider: the cap and the meter are
policy, the providers are plumbing, and mixing the two would mean implementing
the same rule three times and getting it wrong once.

Wraps any :class:`~app.providers.sms.base.SmsSender`. Where the fleet is
spending its **own** aggregator account the cost recorded is zero — which is not
the same as free, and is exactly what makes the bring-your-own tier legible on
an invoice.
"""
from __future__ import annotations

import uuid

from app.core.logging import get_logger
from app.modules.enums import UsageKind
from app.modules.metering.service import MeteringService
from app.providers.sms.base import SmsSender

logger = get_logger(__name__)


class MeteredSmsSender:
    """Cap, send, record — in that order, and the order matters.

    Recording before sending would bill for texts that never went out; sending
    before capping would defeat the cap. So the budget is consulted first, the
    provider second, and the meter only once the provider has accepted it.
    """

    def __init__(
        self,
        inner: SmsSender,
        metering: MeteringService,
        *,
        cost_minor: int,
        provider: str = "",
        delivery_id: uuid.UUID | None = None,
    ) -> None:
        self._inner = inner
        self._metering = metering
        self._cost_minor = cost_minor
        self._provider = provider
        self._delivery_id = delivery_id

    async def send(
        self, phone: str, message: str, *, essential: bool = True
    ) -> None:
        if not await self._metering.may_send(essential=essential):
            # Suppressed, not failed. The caller is best-effort either way, and
            # raising here would turn a billing decision into a broken feature.
            logger.info("sms_suppressed_by_budget", essential=essential)
            return

        await self._inner.send(phone, message, essential=essential)

        await self._metering.record(
            UsageKind.SMS,
            # One text per recipient per message. Idempotent on a retry, which
            # is what stops a redelivered task billing a fleet twice.
            external_event_id=_event_id(self._delivery_id, phone, message),
            provider_cost_minor=self._cost_minor,
            delivery_id=self._delivery_id,
            provider=self._provider,
        )


def _event_id(delivery_id: uuid.UUID | None, phone: str, message: str) -> str:
    """A stable key for "this exact text to this number for this job".

    Hashed on the message so a retry of the same send dedupes while a genuinely
    different text to the same recipient — a tracking link, then a delay
    notice — is metered separately. ``blake2b`` rather than ``hash``: the
    built-in is salted per process, so it would produce a different key on every
    worker and dedupe nothing.
    """
    import hashlib

    digest = hashlib.blake2b(message.encode(), digest_size=8).hexdigest()
    return f"sms:{delivery_id or 'none'}:{phone}:{digest}"
