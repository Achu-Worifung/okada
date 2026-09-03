"""HTTP routes for the deliveries module."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import Response

from app.core.config import Settings, get_settings
from app.core.deps import GeoProviderDep, PaginationDep, PaystackProviderDep
from app.core.exceptions import ForbiddenError
from app.core.redis import redis_enabled
from app.core.security import CurrentUserId, DbSession
from app.core.storage import build_file_storage
from app.modules.api_keys.emitter import CeleryWebhookEmitter, NullWebhookEmitter
from app.modules.calls.factory import build_call_teardown
from app.modules.deliveries.models import Delivery
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.schemas import (
    DeliveryCreate,
    DeliveryRatingCreate,
    DeliveryRead,
    DeliveryStatusUpdate,
    OrderRead,
)
from app.modules.deliveries.service import DeliveryService
from app.modules.dispatch.dispatcher import CeleryDispatcher, NullDispatcher
from app.modules.disputes.window import dispute_deadline
from app.modules.metering.factory import build_metered_sms_sender
from app.modules.notifications.factory import build_notifier
from app.modules.payments.repository import PaymentRepository
from app.modules.payments.service import PaymentService
from app.modules.pricing.service import PricingService
from app.modules.tenant_settings.runtime import RuntimeSettingsDep
from app.modules.tracking.broadcaster import DeliveryBroadcaster, get_broadcaster
from app.modules.users.repository import UserRepository
from app.modules.users.service import UserService

router = APIRouter(prefix="/deliveries", tags=["deliveries"])


def get_delivery_service(
    session: DbSession,
    geo: GeoProviderDep,
    paystack: PaystackProviderDep,
    settings: RuntimeSettingsDep,
    broadcaster: Annotated[DeliveryBroadcaster, Depends(get_broadcaster)],
) -> DeliveryService:
    return DeliveryService(
        repository=DeliveryRepository(session),
        pricing=PricingService(settings),
        geo=geo,
        payments=PaymentService(repository=PaymentRepository(session), paystack=paystack),
        broadcaster=broadcaster,
        dispatcher=CeleryDispatcher() if redis_enabled() else NullDispatcher(),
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


def get_user_service(session: DbSession) -> UserService:
    return UserService(UserRepository(session))


DeliveryServiceDep = Annotated[DeliveryService, Depends(get_delivery_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]


@router.post("", response_model=DeliveryRead, status_code=status.HTTP_201_CREATED)
async def create_delivery(
    payload: DeliveryCreate,
    user_id: CurrentUserId,
    service: DeliveryServiceDep,
    users: UserServiceDep,
) -> DeliveryRead:
    sender = await users.get(user_id)
    delivery = await service.create(sender, payload)
    return DeliveryRead.model_validate(delivery)


@router.post("/order", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: DeliveryCreate,
    user_id: CurrentUserId,
    service: DeliveryServiceDep,
    users: UserServiceDep,
) -> OrderRead:
    """Book a multi-drop order. Drops heading the same way ride with one rider;
    drops that diverge in direction are split into separate deliveries, each
    dispatched to its own rider, linked by a shared order id."""
    sender = await users.get(user_id)
    deliveries = await service.create_order(sender, payload)
    return OrderRead(
        order_group_id=deliveries[0].order_group_id,
        split=len(deliveries) > 1,
        deliveries=[DeliveryRead.model_validate(d) for d in deliveries],
    )


def _for_sender(delivery: Delivery, settings: Settings) -> DeliveryRead:
    """A delivery as its sender sees it, carrying the reporting deadline.

    Only the sender's own reads get ``disputable_until``: it exists so the app
    can stop offering a report flow that the API would refuse, and nobody else
    has a use for it."""
    read = DeliveryRead.model_validate(delivery)
    return read.model_copy(
        update={"disputable_until": dispute_deadline(delivery, settings)}
    )


@router.get("", response_model=list[DeliveryRead])
async def list_deliveries(
    user_id: CurrentUserId,
    service: DeliveryServiceDep,
    settings: RuntimeSettingsDep,
    pagination: PaginationDep,
) -> list[DeliveryRead]:
    deliveries = await service.list_for_sender(
        user_id, limit=pagination.limit, offset=pagination.offset
    )
    return [_for_sender(d, settings) for d in deliveries]


@router.get("/{delivery_id}", response_model=DeliveryRead)
async def get_delivery(
    delivery_id: uuid.UUID,
    user_id: CurrentUserId,
    service: DeliveryServiceDep,
    settings: RuntimeSettingsDep,
) -> DeliveryRead:
    delivery = await service.get_for_sender(delivery_id, user_id)
    return _for_sender(delivery, settings)


@router.get("/{delivery_id}/proof")
async def get_proof_photo(
    delivery_id: uuid.UUID, user_id: CurrentUserId, service: DeliveryServiceDep
) -> Response:
    """The sender views the rider's proof-of-delivery photo."""
    data = await service.load_proof_photo(delivery_id, user_id)
    return Response(content=data, media_type=_sniff_image_type(data))


@router.get("/{delivery_id}/stops/{stop_id}/proof")
async def get_stop_proof_photo(
    delivery_id: uuid.UUID,
    stop_id: uuid.UUID,
    user_id: CurrentUserId,
    service: DeliveryServiceDep,
) -> Response:
    """The sender views a waypoint's proof-of-delivery photo."""
    data = await service.load_stop_proof_photo(delivery_id, user_id, stop_id)
    return Response(content=data, media_type=_sniff_image_type(data))


def _sniff_image_type(data: bytes) -> str:
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


@router.post("/{delivery_id}/cancel", response_model=DeliveryRead)
async def cancel_delivery(
    delivery_id: uuid.UUID, user_id: CurrentUserId, service: DeliveryServiceDep
) -> DeliveryRead:
    delivery = await service.cancel(delivery_id, user_id)
    return DeliveryRead.model_validate(delivery)


@router.post("/{delivery_id}/rating", response_model=DeliveryRead)
async def rate_delivery(
    delivery_id: uuid.UUID,
    payload: DeliveryRatingCreate,
    user_id: CurrentUserId,
    service: DeliveryServiceDep,
) -> DeliveryRead:
    """The sender rates the rider once a delivery is complete (one rating each)."""
    delivery = await service.rate(delivery_id, user_id, payload)
    return DeliveryRead.model_validate(delivery)


@router.post("/{delivery_id}/status", response_model=DeliveryRead)
async def update_delivery_status(
    delivery_id: uuid.UUID,
    payload: DeliveryStatusUpdate,
    _user_id: CurrentUserId,
    service: DeliveryServiceDep,
    settings: Annotated[Settings, Depends(get_settings)],
) -> DeliveryRead:
    """Unauthorized lifecycle shim that powers the tracking demo.

    This bypasses rider authorization, so it is only available in debug builds;
    real rider actions go through ``POST /riders/deliveries/{id}/status``.
    """
    if not settings.debug:
        raise ForbiddenError("Use the rider status endpoint.")
    delivery = await service.update_status(delivery_id, payload)
    return DeliveryRead.model_validate(delivery)
