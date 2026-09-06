"""Wire a fully-collaborated :class:`CallService` from a session + settings.

Used by the calls HTTP layer and, as a :class:`~app.modules.calls.base.CallTeardown`,
by the delivery service to close a trip's masked sessions on completion.
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.calls.base import CallTeardown
from app.modules.calls.repository import CallSessionRepository
from app.modules.calls.service import CallService
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.users.repository import UserRepository
from app.providers.sms.factory import build_sms_sender
from app.providers.telephony.factory import build_call_provider


def build_call_service(session: AsyncSession, settings: Settings) -> CallService:
    return CallService(
        deliveries=DeliveryRepository(session),
        users=UserRepository(session),
        sessions=CallSessionRepository(session),
        provider=build_call_provider(settings),
        sms_sender=build_sms_sender(settings),
        session_ttl_s=settings.call_session_ttl_s,
        settings=settings,
    )


def build_call_teardown(session: AsyncSession, settings: Settings) -> CallTeardown:
    """The delivery lifecycle's seam for ending calls — a live service always,
    since the fake provider makes teardown a harmless no-op offline."""
    return build_call_service(session, settings)
