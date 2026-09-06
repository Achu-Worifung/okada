"""One place that wires a metered SMS sender.

Kept beside the plain factory rather than inside it: metering needs a database
session and the provider does not, so folding the two together would drag a
session into every call site that only wants to send a text.
"""
from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.metering.service import MeteringService
from app.modules.metering.sms import MeteredSmsSender
from app.providers.sms.base import SmsSender
from app.providers.sms.factory import build_sms_sender


def build_metered_sms_sender(
    session: AsyncSession,
    settings: Settings,
    *,
    delivery_id: uuid.UUID | None = None,
) -> SmsSender:
    """The configured sender, counting what it spends against the fleet's cap.

    Cost is recorded as zero when the fleet is on its own aggregator account:
    the text still happened and is still metered — a fleet wants to see its own
    volume — but it cost *us* nothing, and billing it back would be inventing a
    charge.
    """
    inner = build_sms_sender(settings)
    # ``arkesel_api_key`` here is already the fleet's own key where it set one
    # (see tenant_settings/credentials.py), so this is the bring-your-own test.
    ours = settings.arkesel_api_key is None or _is_ours(settings)
    return MeteredSmsSender(
        inner,
        MeteringService(session),
        cost_minor=settings.sms_cost_minor if ours else 0,
        provider=settings.sms_provider,
        delivery_id=delivery_id,
    )


def _is_ours(settings: Settings) -> bool:
    """Whether the key in play is the platform's rather than a fleet's.

    Compared against the raw environment, because ``settings`` at this point may
    already carry a tenant's substituted key.
    """
    from app.core.config import get_settings

    return settings.arkesel_api_key == get_settings().arkesel_api_key
