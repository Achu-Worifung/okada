"""HTTP routes for the riders module — profile, presence, location, nearby, offers."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.deps import PaginationDep
from app.core.security import CurrentUserId, DbSession
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.schemas import (
    DeliveryRead,
    DeliveryStatusUpdate,
    RiderEarningsRead,
)
from app.modules.riders.deps import (
    DeliveryServiceDep,
    DispatchServiceDep,
    RiderLocationStoreDep,
)
from app.modules.riders.repository import RiderRepository
from app.modules.riders.schemas import (
    NearbyRiderRead,
    RiderLocationUpdate,
    RiderOnlineUpdate,
    RiderRead,
)
from app.modules.riders.service import RiderService
from app.modules.tracking.broadcaster import DeliveryBroadcaster, get_broadcaster

router = APIRouter(prefix="/riders", tags=["riders"])


def get_rider_service(session: DbSession) -> RiderService:
    return RiderService(RiderRepository(session))


RiderServiceDep = Annotated[RiderService, Depends(get_rider_service)]


@router.get("/me", response_model=RiderRead)
async def read_rider(user_id: CurrentUserId, service: RiderServiceDep) -> RiderRead:
    rider = await service.get_or_create(user_id)
    return RiderRead.model_validate(rider)


@router.post("/online", response_model=RiderRead)
async def set_online(
    payload: RiderOnlineUpdate,
    user_id: CurrentUserId,
    service: RiderServiceDep,
    locations: RiderLocationStoreDep,
) -> RiderRead:
    rider = await service.set_online(user_id, payload)
    # Mirror availability into the live geo-index/presence.
    if payload.is_online and payload.current_lat is not None and payload.current_lng is not None:
        await locations.heartbeat(user_id, payload.current_lat, payload.current_lng)
    elif not payload.is_online:
        await locations.go_offline(user_id)
    return RiderRead.model_validate(rider)


@router.post("/location", status_code=204)
async def update_location(
    payload: RiderLocationUpdate,
    user_id: CurrentUserId,
    session: DbSession,
    locations: RiderLocationStoreDep,
    broadcaster: Annotated[DeliveryBroadcaster, Depends(get_broadcaster)],
) -> None:
    """Heartbeat published by an online rider (every ~4–5s) to stay dispatchable.

    While the rider is on an active job, the same heartbeat feeds their live GPS
    to the sender's tracking channel (populating the lat/lng the tracking WS has
    always carried), so the sender's map shows the real rider, not a status guess.
    """
    await locations.heartbeat(user_id, payload.lat, payload.lng)
    delivery = await DeliveryRepository(session).get_active_for_rider(user_id)
    if delivery is not None:
        await broadcaster.publish(
            delivery.id,
            {
                "type": "location",
                "delivery_id": str(delivery.id),
                "lat": payload.lat,
                "lng": payload.lng,
            },
        )


@router.get("/nearby", response_model=list[NearbyRiderRead])
async def nearby_riders(
    _user_id: CurrentUserId,
    locations: RiderLocationStoreDep,
    lat: Annotated[float, Query(ge=-90, le=90)],
    lng: Annotated[float, Query(ge=-180, le=180)],
    radius_km: Annotated[float, Query(gt=0, le=50)] = 5.0,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[NearbyRiderRead]:
    riders = await locations.nearby(lat, lng, radius_km=radius_km, limit=limit)
    return [
        NearbyRiderRead(
            user_id=r.user_id,
            lat=r.lat,
            lng=r.lng,
            distance_km=round(r.distance_km, 3),
            eta_min=r.eta_min,
        )
        for r in riders
    ]


@router.post("/offers/{delivery_id}/accept", response_model=DeliveryRead)
async def accept_offer(
    delivery_id: uuid.UUID,
    user_id: CurrentUserId,
    dispatch: DispatchServiceDep,
) -> DeliveryRead:
    """The offered rider accepts — atomically wins the job (409 if already gone)."""
    delivery = await dispatch.accept(delivery_id, user_id)
    return DeliveryRead.model_validate(delivery)


@router.post("/offers/{delivery_id}/decline", status_code=204)
async def decline_offer(
    delivery_id: uuid.UUID,
    user_id: CurrentUserId,
    dispatch: DispatchServiceDep,
) -> None:
    """The offered rider declines — dispatch immediately tries the next candidate."""
    await dispatch.decline(delivery_id, user_id)


@router.get("/earnings", response_model=RiderEarningsRead)
async def read_earnings(
    user_id: CurrentUserId,
    service: DeliveryServiceDep,
    pagination: PaginationDep,
) -> RiderEarningsRead:
    """The rider's earnings summary + completed-delivery history (paginated)."""
    earnings = await service.earnings_for_rider(
        user_id, limit=pagination.limit, offset=pagination.offset
    )
    return RiderEarningsRead.model_validate(earnings)


@router.get("/active", response_model=DeliveryRead | None)
async def read_active_delivery(
    user_id: CurrentUserId, service: DeliveryServiceDep
) -> DeliveryRead | None:
    """The rider's current in-progress job, or null — for resuming after a cold
    restart when the app doesn't have the delivery id."""
    delivery = await service.active_for_rider(user_id)
    return DeliveryRead.model_validate(delivery) if delivery is not None else None


@router.get("/deliveries/{delivery_id}", response_model=DeliveryRead)
async def read_rider_delivery(
    delivery_id: uuid.UUID, user_id: CurrentUserId, service: DeliveryServiceDep
) -> DeliveryRead:
    """Re-hydrate a specific assigned job (the active-job screen, relaunched)."""
    delivery = await service.get_for_rider(delivery_id, user_id)
    return DeliveryRead.model_validate(delivery)


@router.post("/deliveries/{delivery_id}/status", response_model=DeliveryRead)
async def advance_delivery(
    delivery_id: uuid.UUID,
    payload: DeliveryStatusUpdate,
    user_id: CurrentUserId,
    service: DeliveryServiceDep,
) -> DeliveryRead:
    """The assigned rider advances their job (picked_up → in_transit → delivered)."""
    delivery = await service.advance_by_rider(delivery_id, user_id, payload)
    return DeliveryRead.model_validate(delivery)
