"""HTTP routes for the riders module — profile, presence, location, nearby, offers."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile

from app.core.deps import GeoProviderDep, PaginationDep
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ProviderError,
)
from app.core.logging import get_logger
from app.core.security import CurrentUserId, DbSession
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.schemas import (
    DeliveryRead,
    DeliveryStatusUpdate,
    StopComplete,
)
from app.modules.enums import RiderPayMode
from app.modules.regions.deps import RegionServiceDep
from app.modules.riders.deps import (
    DeliveryServiceDep,
    DispatchServiceDep,
    OfferStoreDep,
    RiderLocationStoreDep,
)
from app.modules.riders.location_store import eta_minutes_from_km
from app.modules.riders.models import RiderShift
from app.modules.riders.privacy import haversine_km, snap_position
from app.modules.riders.repository import RiderRepository, RiderShiftRepository
from app.modules.riders.schemas import (
    NearbyRiderRead,
    RiderEarningsRead,
    RiderLocationUpdate,
    RiderOnlineUpdate,
    RiderRead,
    RiderRegionUpdate,
    ShiftRead,
)
from app.modules.riders.service import RiderService, ShiftService
from app.modules.tenant_settings.deps import TenantSettingsServiceDep
from app.modules.tenant_settings.runtime import RuntimeSettingsDep
from app.modules.tracking.broadcaster import (
    DeliveryBroadcaster,
    fleet_channel,
    get_broadcaster,
)
from app.modules.users.repository import UserRepository
from app.modules.verification.deps import VerificationServiceDep
from app.providers.maps.base import GeoPoint

logger = get_logger(__name__)

router = APIRouter(prefix="/riders", tags=["riders"])

def get_rider_service(session: DbSession) -> RiderService:
    return RiderService(RiderRepository(session))


RiderServiceDep = Annotated[RiderService, Depends(get_rider_service)]


def get_shift_service(
    session: DbSession,
    settings: RuntimeSettingsDep,
    platform: TenantSettingsServiceDep,
) -> ShiftService:
    return ShiftService(
        RiderShiftRepository(session), RiderRepository(session), settings, platform
    )


ShiftServiceDep = Annotated[ShiftService, Depends(get_shift_service)]


def _shift_read(shift: RiderShift, service: ShiftService) -> ShiftRead:
    """Serialize a shift, filling in the auto–clock-out time for an open one."""
    read = ShiftRead.model_validate(shift)
    read.must_end_by = service.must_end_by(shift)
    return read


@router.get("/me", response_model=RiderRead)
async def read_rider(user_id: CurrentUserId, service: RiderServiceDep) -> RiderRead:
    rider = await service.get_or_create(user_id)
    return RiderRead.model_validate(rider)


@router.post("/region", response_model=RiderRead)
async def set_region(
    payload: RiderRegionUpdate,
    user_id: CurrentUserId,
    regions: RegionServiceDep,
) -> RiderRead:
    """Pick (or change) the service region the rider works in.

    Rejected with 409 when the chosen region has already reached its rider cap,
    so the app can steer the rider to a region that's still open."""
    rider = await regions.assign_rider(user_id, payload.region_id)
    return RiderRead.model_validate(rider)


# --- Hourly shifts (launch pay) ------------------------------------------


@router.post("/shifts/clock-in", response_model=ShiftRead, status_code=201)
async def clock_in(user_id: CurrentUserId, service: ShiftServiceDep) -> ShiftRead:
    """Start a shift. Hourly-paid riders earn wages for the time on shift.

    Rejected with 409 once the rider has hit the daily hour limit — the app
    reads ``must_end_by`` on the returned shift to auto–clock-out at the cap."""
    shift = await service.clock_in(user_id)
    return _shift_read(shift, service)


@router.post("/shifts/clock-out", response_model=ShiftRead)
async def clock_out(user_id: CurrentUserId, service: ShiftServiceDep) -> ShiftRead:
    """End the current shift; wages are frozen from the elapsed time (capped at
    the hours still left in the rider's daily allowance)."""
    shift = await service.clock_out(user_id)
    return _shift_read(shift, service)


@router.get("/shifts/active", response_model=ShiftRead)
async def active_shift(user_id: CurrentUserId, service: ShiftServiceDep) -> ShiftRead:
    """The rider's currently-open shift, or 404 when they're clocked out."""
    shift = await service.active(user_id)
    if shift is None:
        raise NotFoundError("You are not clocked in.")
    return _shift_read(shift, service)


@router.get("/shifts", response_model=list[ShiftRead])
async def list_shifts(
    user_id: CurrentUserId, service: ShiftServiceDep, pagination: PaginationDep
) -> list[ShiftRead]:
    """The rider's shift history, newest first."""
    shifts = await service.list_for_user(
        user_id, limit=pagination.limit, offset=pagination.offset
    )
    return [_shift_read(s, service) for s in shifts]


@router.post("/online", response_model=RiderRead)
async def set_online(
    payload: RiderOnlineUpdate,
    user_id: CurrentUserId,
    session: DbSession,
    service: RiderServiceDep,
    shifts: ShiftServiceDep,
    locations: RiderLocationStoreDep,
    verification: VerificationServiceDep,
    regions: RegionServiceDep,
    broadcaster: Annotated[DeliveryBroadcaster, Depends(get_broadcaster)],
) -> RiderRead:
    # A banned rider can never come back online (and so never gets dispatched).
    # Going offline is always allowed, so a rider banned mid-shift can still drop.
    if payload.is_online:
        user = await UserRepository(session).get(user_id)
        if user is not None and user.is_banned:
            raise ForbiddenError(
                "Your rider account is suspended. Contact support.",
                details={"reason": "banned"},
            )
    # Only verified riders may go online (and thus receive offers). Going
    # offline is always allowed — never strand an unverified rider online.
    if payload.is_online and not await verification.is_verified(user_id):
        raise ForbiddenError(
            "Complete rider verification before going online.",
            details={"reason": "verification_required"},
        )
    # A rider coming back after being waitlisted for inactivity: try to hand them
    # their old region spot back before they go online. Raises (region full/gone)
    # if it can't, steering them to pick another region; a no-op otherwise.
    if payload.is_online:
        await regions.restore_from_waitlist(user_id)
    # A rider who's hit their fatigue cap can't go back online to keep taking
    # jobs. Going offline is always allowed.
    if payload.is_online and await shifts.at_daily_limit(user_id):
        raise ConflictError(
            "You've reached your daily hour limit. Take a break — you can go "
            "online again later.",
            details={"reason": "hour_limit_reached"},
        )
    rider = await service.set_online(user_id, payload)
    # Mirror availability into the live geo-index/presence.
    if payload.is_online and payload.current_lat is not None and payload.current_lng is not None:
        await locations.heartbeat(user_id, payload.current_lat, payload.current_lng)
    elif not payload.is_online:
        await locations.go_offline(user_id)
    # Either way the board should stop showing a stale dot the moment a rider
    # signs off, rather than waiting for the presence key to age out.
    await broadcaster.publish_channel(
        fleet_channel(),
        {
            "type": "rider_presence",
            "rider_id": str(user_id),
            "online": bool(payload.is_online),
        },
    )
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
    # And to the fleet's own channel, unconditionally — the console board needs
    # the *idle* riders most of all, since those are the ones a dispatcher can
    # give work to. The delivery publish above is conditional because it feeds
    # one sender's tracking map; this one is not, because it feeds the board.
    await broadcaster.publish_channel(
        fleet_channel(),
        {
            "type": "rider_location",
            "rider_id": str(user_id),
            "lat": payload.lat,
            "lng": payload.lng,
            "delivery_id": str(delivery.id) if delivery is not None else None,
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

    # Expose only a coarsened, query-independent position (not the exact GEO
    # fix), and derive everything else from *that* so nothing extra leaks.
    # Snapping first also means the routed distance below is measured to the
    # fuzzed point, so repeated queries can't converge on a rider's true spot.
    snapped = [snap_position(r.lat, r.lng) for r in riders]

    try:
        road_km = await geo.distance_km_many(
            GeoPoint(lat=lat, lng=lng, address=""),
            [GeoPoint(lat=slat, lng=slng, address="") for slat, slng in snapped],
        )
    except ProviderError:
        logger.warning("nearby_riders_road_distance_unavailable")
        road_km = [haversine_km(lat, lng, slat, slng) for slat, slng in snapped]

    return [
        NearbyRiderRead(
            user_id=r.user_id,
            lat=slat,
            lng=slng,
            distance_km=round(d, 3),
            eta_min=eta_minutes_from_km(d),
        )
        for r, (slat, slng), d in zip(riders, snapped, road_km, strict=True)
    ]


@router.get("/offers/current")
async def current_offer(
    user_id: CurrentUserId,
    offers: OfferStoreDep,
    settings: RuntimeSettingsDep,
) -> dict:
    """The job offer currently outstanding for the calling rider, if any.

    The accept pop-up is normally driven by a live `/ws/rider` frame, but a
    notification tap that cold-starts or foregrounds the app can land on the
    rider screen *after* that frame was published — the socket may not be up,
    or the rider isn't locally "online" yet. This lets the app deterministically
    ask "is there an offer waiting for me?" and present the sheet, closing the
    race between the tap and the WebSocket. Returns the same shape as the WS
    offer frame (parsed by the same client model), with ``expires_in_s`` set to
    the *remaining* accept window. 404 when nothing is outstanding.
    """
    event = await offers.get_rider_offer(user_id)
    if event is None:
        raise NotFoundError("No offer is currently outstanding for this rider.")
    # The offer key outlives the accept window by the grace period; subtract it
    # so the rider sees the time they actually have left, not a fresh countdown.
    ttl_ms = await offers.get_rider_offer_ttl_ms(user_id)
    remaining_s = round(ttl_ms / 1000) - settings.dispatch_offer_grace_s
    if remaining_s <= 0:
        # Past the accept window (only grace left) — treat as gone.
        raise NotFoundError("No offer is currently outstanding for this rider.")
    return {**event, "expires_in_s": remaining_s}


@router.post("/offers/{delivery_id}/accept", response_model=DeliveryRead)
async def accept_offer(
    delivery_id: uuid.UUID,
    user_id: CurrentUserId,
    session: DbSession,
    dispatch: DispatchServiceDep,
    verification: VerificationServiceDep,
) -> DeliveryRead:
    """The offered rider accepts — atomically wins the job (409 if already gone).

    Ban and verification are both re-checked here as defence in depth. Offers
    only reach online (hence verified, un-banned) riders, but a status that
    changed while the rider was online — or a direct call to this endpoint —
    must never let a banned or unverified rider take a delivery. Going offline
    is what stops the offers; winning a job is what puts them on the road, so
    this is the line that matters most.
    """
    user = await UserRepository(session).get(user_id)
    if user is not None and user.is_banned:
        raise ForbiddenError(
            "Your rider account is suspended. Contact support.",
            details={"reason": "banned"},
        )
    if not await verification.is_verified(user_id):
        raise ForbiddenError(
            "Complete rider verification before accepting deliveries.",
            details={"reason": "verification_required"},
        )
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
    user_id: CurrentUserId,
    service: DeliveryServiceDep,
    platform: TenantSettingsServiceDep,
    session: DbSession,
) -> RiderEarningsRead:
    """Completed-delivery count and earnings — fare from deliveries plus wages
    from hourly shifts.

    This is a *statement of work done*, not a wallet: no balance, no hold, no
    withdrawal. The fleet pays its own riders, so the money never sits with us
    and there is nothing here to pay out.
    """
    completed, delivery_earned = await service.earnings_for_rider(user_id)
    hourly_earned = await RiderShiftRepository(session).total_earnings(user_id)
    # Pay mode is the fleet's policy for its riders, not our wage bill.
    settings = await platform.get()
    pay_mode = (
        RiderPayMode.HOURLY if settings.hourly_pay_enabled else RiderPayMode.PER_DELIVERY
    )
    return RiderEarningsRead(
        completed_deliveries=completed,
        total_earned=round(delivery_earned + hourly_earned, 2),
        pay_mode=pay_mode,
        delivery_earned=round(delivery_earned, 2),
        hourly_earned=round(hourly_earned, 2),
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
