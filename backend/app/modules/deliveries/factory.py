"""One place that wires a fully-collaborated :class:`DeliveryService`.

Used by the HTTP layer and by Celery tasks so both build the service identically.
The dispatcher is real (Celery) only when Redis is configured; otherwise a no-op,
so the app still runs single-worker without a broker.
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.redis import redis_enabled
from app.core.storage import build_file_storage
from app.modules.api_keys.emitter import CeleryWebhookEmitter, NullWebhookEmitter
from app.modules.calls.factory import build_call_teardown
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.service import DeliveryService
from app.modules.dispatch.dispatcher import CeleryDispatcher, Dispatcher, NullDispatcher
from app.modules.metering.factory import build_metered_sms_sender
from app.modules.notifications.factory import build_notifier
from app.modules.payments.repository import PaymentRepository
from app.modules.payments.service import PaymentService
from app.modules.pricing.service import PricingService
from app.modules.tracking.broadcaster import get_broadcaster
from app.providers.maps.factory import build_geo_provider
from app.providers.payments_paystack.factory import build_paystack_provider


def build_delivery_service(
    session: AsyncSession,
    settings: Settings,
    *,
    dispatcher: Dispatcher | None = None,
) -> DeliveryService:
    if dispatcher is None:
        dispatcher = CeleryDispatcher() if redis_enabled() else NullDispatcher()
    return DeliveryService(
        repository=DeliveryRepository(session),
        pricing=PricingService(settings),
        geo=build_geo_provider(settings),
        payments=PaymentService(
            repository=PaymentRepository(session),
            paystack=build_paystack_provider(settings),
        ),
        broadcaster=get_broadcaster(),
        dispatcher=dispatcher,
        notifier=build_notifier(session, settings),
        sms_sender=build_metered_sms_sender(session, settings),
        storage=build_file_storage(settings),
        call_teardown=build_call_teardown(session, settings),
        webhook_emitter=(
            CeleryWebhookEmitter() if redis_enabled() else NullWebhookEmitter()
        ),
        web_base_url=settings.web_base_url,
        max_delivery_distance_km=settings.max_delivery_distance_km,
    )
