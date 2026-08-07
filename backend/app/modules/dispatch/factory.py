"""Wire a :class:`DispatchService` from a session + Redis client + settings."""
from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.deliveries.factory import build_delivery_service
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.dispatch.dispatcher import Dispatcher
from app.modules.dispatch.offer_store import OfferStore
from app.modules.dispatch.service import DispatchService
from app.modules.notifications.factory import build_notifier
from app.modules.riders.location_store import RiderLocationStore
from app.modules.riders.repository import RiderRepository, RiderShiftRepository
from app.modules.tracking.broadcaster import get_broadcaster

if TYPE_CHECKING:
    from redis.asyncio import Redis


def build_dispatch_service(
    session: AsyncSession,
    redis: Redis,
    settings: Settings,
    dispatcher: Dispatcher,
) -> DispatchService:
    return DispatchService(
        repository=DeliveryRepository(session),
        deliveries=build_delivery_service(session, settings, dispatcher=dispatcher),
        locations=RiderLocationStore(
            redis,
            presence_ttl_s=settings.rider_presence_ttl_s,
            available_ttl_s=settings.rider_available_ttl_s,
        ),
        riders=RiderRepository(session),
        shifts=RiderShiftRepository(session),
        # Offer/tried/radius state outlives one attempt but should not leak forever.
        offers=OfferStore(redis, state_ttl_s=settings.dispatch_deadline_s + 60),
        broadcaster=get_broadcaster(),
        dispatcher=dispatcher,
        settings=settings,
        notifier=build_notifier(session, settings),
    )
