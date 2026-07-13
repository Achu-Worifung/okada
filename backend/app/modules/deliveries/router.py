"""HTTP routes for the deliveries module."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.config import Settings, get_settings
from app.core.deps import GeoProviderDep, PaginationDep, PaystackProviderDep
from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.redis import redis_enabled
from app.core.security import CurrentUserId, DbSession
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.schemas import (
    DeliveryCreate,
    DeliveryRead,
    DeliveryStatusUpdate,
    PackageRead,
    PackageStatusUpdate,
)
from app.modules.deliveries.service import DeliveryService
from app.modules.dispatch.dispatcher import CeleryDispatcher, NullDispatcher
from app.modules.notifications.factory import build_notifier
from app.modules.payments.repository import PaymentRepository
from app.modules.payments.service import PaymentService
from app.modules.pricing.service import PricingService
from app.modules.tracking.broadcaster import DeliveryBroadcaster, get_broadcaster
from app.modules.users.repository import UserRepository
from app.modules.users.service import UserService

router = APIRouter(prefix="/deliveries", tags=["deliveries"])


def get_delivery_service(
    session: DbSession,
    geo: GeoProviderDep,
    paystack: PaystackProviderDep,
    settings: Annotated[Settings, Depends(get_settings)],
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


@router.get("", response_model=list[DeliveryRead])
async def list_deliveries(
    user_id: CurrentUserId,
    service: DeliveryServiceDep,
    pagination: PaginationDep,
) -> list[DeliveryRead]:
    deliveries = await service.list_for_sender(
        user_id, limit=pagination.limit, offset=pagination.offset
    )
    return [DeliveryRead.model_validate(d) for d in deliveries]


@router.get("/{delivery_id}", response_model=DeliveryRead)
async def get_delivery(
    delivery_id: uuid.UUID, user_id: CurrentUserId, service: DeliveryServiceDep
) -> DeliveryRead:
    delivery = await service.get_for_sender(delivery_id, user_id)
    return DeliveryRead.model_validate(delivery)


@router.get("/{delivery_id}/packages/{package_id}", response_model=PackageRead)
async def get_package(
    delivery_id: uuid.UUID,
    package_id: uuid.UUID,
    user_id: CurrentUserId,
    service: DeliveryServiceDep,
) -> PackageRead:
    delivery = await service.get_for_sender(delivery_id, user_id)
    package = next((p for p in delivery.packages if p.id == package_id), None)
    if package is None:
        raise NotFoundError("Package not found on this delivery.")
    return PackageRead.model_validate(package)


@router.post("/{delivery_id}/cancel", response_model=DeliveryRead)
async def cancel_delivery(
    delivery_id: uuid.UUID, user_id: CurrentUserId, service: DeliveryServiceDep
) -> DeliveryRead:
    delivery = await service.cancel(delivery_id, user_id)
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


@router.post("/{delivery_id}/packages/{package_id}/status", response_model=DeliveryRead)
async def update_package_status(
    delivery_id: uuid.UUID,
    package_id: uuid.UUID,
    payload: PackageStatusUpdate,
    _user_id: CurrentUserId,
    service: DeliveryServiceDep,
    settings: Annotated[Settings, Depends(get_settings)],
) -> DeliveryRead:
    """Unauthorized per-package lifecycle shim that powers the tracking demo.

    This bypasses rider authorization, so it is only available in debug builds;
    real rider actions go through
    ``POST /riders/deliveries/{id}/packages/{package_id}/status``.
    """
    if not settings.debug:
        raise ForbiddenError("Use the rider status endpoint.")
    delivery = await service.update_package_status(delivery_id, package_id, payload)
    return DeliveryRead.model_validate(delivery)
