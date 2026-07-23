"""HTTP routes for the riders module — profile, presence, location, nearby, offers."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile

from app.core.deps import GeoProviderDep, PaginationDep
from app.core.exceptions import ForbiddenError, NotFoundError, ProviderError
from app.core.logging import get_logger
from app.core.security import CurrentUserId, DbSession
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.schemas import (
    DeliveryRead,
    DeliveryStatusUpdate,
    StopComplete,
)
from app.modules.payouts.repository import PayoutRepository
from app.modules.riders.deps import (
    DeliveryServiceDep,
    DispatchServiceDep,
    RiderLocationStoreDep,
)
from app.modules.riders.location_store import eta_minutes_from_km
from app.modules.riders.repository import RiderRepository
from app.modules.riders.schemas import (
    NearbyRiderRead,
    RiderEarningsRead,
    RiderLocationUpdate,
    RiderOnlineUpdate,
    RiderRead,
)
from app.modules.riders.service import RiderService
from app.modules.tracking.broadcaster import DeliveryBroadcaster, get_broadcaster
from app.modules.verification.deps import VerificationServiceDep
from app.providers.maps.base import GeoPoint

logger = get_logger(__name__)

router = APIRouter(prefix="/riders", tags=["riders"])

# Snap displayed positions to a ~100m grid — an ambient "riders near you" layer
# doesn't need (and shouldn't expose) a rider's exact location.
_POSITION_SNAP_DP = 3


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
    verification: VerificationServiceDep,
) -> RiderRead:
    # Only verified riders may go online (and thus receive offers). Going
    # offline is always allowed — never strand an unverified rider online.
    if payload.is_online and not await verification.is_verified(user_id):
        raise ForbiddenError(
            "Complete rider verification before going online.",
            details={"reason": "verification_required"},
        )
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
    geo: GeoProviderDep,
    lat: Annotated[float, Query(ge=-90, le=90)],
    lng: Annotated[float, Query(ge=-180, le=180)],
    radius_km: Annotated[float, Query(gt=0, le=50)] = 5.0,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[NearbyRiderRead]:
    """Nearby online riders, sorted by straight-line proximity (cheap, Redis GEO).

    The distance/ETA shown to the caller is then refined to real road distance
    with a single batched provider call (not one call per rider), so the list
    stays fast on this poll-every-6s endpoint. Falls back to the straight-line
    estimate if the routing provider is unavailable.
    """
    riders = await locations.nearby(lat, lng, radius_km=radius_km, limit=limit)
    if not riders:
        return []

    try:
        road_km = await geo.distance_km_many(
            GeoPoint(lat=lat, lng=lng, address=""),
            [GeoPoint(lat=r.lat, lng=r.lng, address="") for r in riders],
        )
    except ProviderError:
        logger.warning("nearby_riders_road_distance_unavailable")
        road_km = [r.distance_km for r in riders]

    return [
        NearbyRiderRead(
            user_id=r.user_id,
            lat=round(r.lat, _POSITION_SNAP_DP),
            lng=round(r.lng, _POSITION_SNAP_DP),
            distance_km=round(d, 3),
            eta_min=eta_minutes_from_km(d),
        )
        for r, d in zip(riders, road_km, strict=True)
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


@router.post("/deliveries/{delivery_id}/proof", response_model=DeliveryRead)
async def upload_proof_photo(
    delivery_id: uuid.UUID,
    user_id: CurrentUserId,
    service: DeliveryServiceDep,
    file: Annotated[UploadFile, File()],
) -> DeliveryRead:
    """The assigned rider uploads the proof-of-delivery photo. Required before
    completing a PHOTO-verified delivery."""
    data = await file.read()
    delivery = await service.set_proof_photo(
        delivery_id, user_id, data=data, content_type=file.content_type
    )
    return DeliveryRead.model_validate(delivery)


@router.get("/deliveries/active", response_model=DeliveryRead)
async def active_delivery(
    user_id: CurrentUserId, service: DeliveryServiceDep
) -> DeliveryRead:
    """The calling rider's current in-progress job.

    Lets the rider app re-hydrate the active-job screen after a cold restart,
    where the delivery would otherwise only be available via router `extra`
    from the accept action (and the sender-scoped `GET /deliveries/{id}` 403s
    a rider).
    """
    delivery = await service.get_active_for_rider(user_id)
    if delivery is None:
        raise NotFoundError("No active delivery for this rider.")
    return DeliveryRead.model_validate(delivery)


@router.get("/deliveries", response_model=list[DeliveryRead])
async def rider_delivery_history(
    user_id: CurrentUserId,
    service: DeliveryServiceDep,
    pagination: PaginationDep,
) -> list[DeliveryRead]:
    """The rider's completed job history."""
    deliveries = await service.list_for_rider(
        user_id, limit=pagination.limit, offset=pagination.offset
    )
    return [DeliveryRead.model_validate(d) for d in deliveries]


@router.get("/earnings", response_model=RiderEarningsRead)
async def rider_earnings(
    user_id: CurrentUserId, service: DeliveryServiceDep, session: DbSession
) -> RiderEarningsRead:
    """Lifetime completed-delivery count, fare earned, and withdrawable balance."""
    completed, total = await service.earnings_for_rider(user_id)
    withdrawn = await PayoutRepository(session).withdrawn_total(user_id)
    return RiderEarningsRead(
        completed_deliveries=completed,
        total_earned=total,
        total_withdrawn=withdrawn,
        available_balance=round(total - withdrawn, 2),
    )


@router.post(
    "/deliveries/{delivery_id}/stops/{stop_id}/delivered",
    response_model=DeliveryRead,
)
async def complete_stop(
    delivery_id: uuid.UUID,
    stop_id: uuid.UUID,
    user_id: CurrentUserId,
    service: DeliveryServiceDep,
    payload: StopComplete | None = None,
) -> DeliveryRead:
    """The assigned rider marks one waypoint drop-off delivered, mid-route.

    For an OTP delivery, ``code`` (the recipient's handover code) is required.
    """
    delivery = await service.complete_stop(
        delivery_id, user_id, stop_id, code=payload.code if payload else None
    )
    return DeliveryRead.model_validate(delivery)


@router.post(
    "/deliveries/{delivery_id}/stops/{stop_id}/proof",
    response_model=DeliveryRead,
)
async def upload_stop_proof_photo(
    delivery_id: uuid.UUID,
    stop_id: uuid.UUID,
    user_id: CurrentUserId,
    service: DeliveryServiceDep,
    file: Annotated[UploadFile, File()],
) -> DeliveryRead:
    """Upload a waypoint's proof-of-delivery photo (before completing it)."""
    data = await file.read()
    delivery = await service.set_stop_proof_photo(
        delivery_id, user_id, stop_id, data=data, content_type=file.content_type
    )
    return DeliveryRead.model_validate(delivery)
