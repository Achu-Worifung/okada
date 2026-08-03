"""WebSocket route streaming live delivery status/location updates.

The client connects to ``/api/v1/track/{delivery_id}``; the server replays the
delivery's event history once, then pushes every subsequent event in real time.
Authentication uses a ``token`` query parameter (WebSocket clients cannot send
Authorization headers reliably across platforms).
"""
from __future__ import annotations

import uuid
import uuid as _uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import get_session_factory
from app.core.deps import GeoProviderDep
from app.core.redis import get_redis, redis_enabled
from app.core.security import DbSession, decode_token
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.dispatch.offer_store import OfferStore
from app.modules.platform.runtime import load_runtime_settings
from app.modules.riders.deps import OptionalRiderLocationStoreDep
from app.modules.tracking.broadcaster import (
    DeliveryBroadcaster,
    get_broadcaster,
    rider_channel,
)
from app.modules.tracking.schemas import PublicTrackingRead
from app.modules.tracking.service import PublicTrackingService

router = APIRouter(tags=["tracking"])


@router.get("/track/{delivery_id}/public", response_model=PublicTrackingRead)
async def get_public_tracking(
    delivery_id: uuid.UUID,
    session: DbSession,
    geo: GeoProviderDep,
    locations: OptionalRiderLocationStoreDep,
    response: Response,
) -> PublicTrackingRead:
    """A PII-redacted snapshot of a delivery's progress for a tracking-link
    holder — the sender or a recipient they shared the reference with. The
    delivery id is the unguessable tracking token; the response carries route
    and status but never phone numbers, fare or the handover code.

    While the trip is live it also carries the rider's current position, so a
    browser can plot the same moving dot the app shows. The web tracking page
    polls this; the mobile app uses the authenticated WebSocket above for a
    live push instead, and a partner may poll it from their own tracking page.

    This is the one endpoint readable from **any** origin. ``CORS_ORIGINS`` is
    the list of *our own* front-ends, and a partner plotting a delivery on their
    own site is not one of them — without this they would have to proxy every
    poll through their server to reach data that needs no key in the first
    place. Nothing here is credentialed: the id in the path is the whole of the
    authorization, so a wildcard grants a browser exactly what a curl already
    has. (Where the origin *is* allow-listed, the CORS middleware overwrites
    this with the specific origin on its way out, which is the same answer.)
    """
    response.headers["Access-Control-Allow-Origin"] = "*"
    return await PublicTrackingService(
        DeliveryRepository(session), geo, locations
    ).get_public(delivery_id)


@router.websocket("/track/{delivery_id}")
async def track_delivery(
    websocket: WebSocket,
    delivery_id: uuid.UUID,
    token: Annotated[str, Query()],
    # Raw config: this handler only needs the JWT secret, and a handshake that
    # fails auth should be rejected without touching the database.
    settings: Annotated[Settings, Depends(get_settings)],
    broadcaster: Annotated[DeliveryBroadcaster, Depends(get_broadcaster)],
    session_factory: Annotated[
        async_sessionmaker[AsyncSession], Depends(get_session_factory)
    ],
) -> None:
    try:
        decode_token(token, settings)
    except Exception:  # noqa: BLE001 - reject the handshake on any auth failure
        await websocket.close(code=4401)
        return

    await websocket.accept()

    # Replay history so a late subscriber sees the current state immediately.
    async with session_factory() as session:
        delivery = await DeliveryRepository(session).get_with_events(delivery_id)
        if delivery is None:
            await websocket.close(code=4404)
            return
        for event in delivery.events:
            await websocket.send_json(
                {
                    "type": "event",
                    "delivery_id": str(delivery_id),
                    "status": event.status.value,
                    "lat": event.lat,
                    "lng": event.lng,
                    "note": event.note,
                    "created_at": event.created_at.isoformat() if event.created_at else None,
                }
            )

    # Stream subsequent events until the client disconnects.
    async with broadcaster.subscribe(delivery_id) as queue:
        try:
            while True:
                event = await queue.get()
                await websocket.send_json(event)
        except WebSocketDisconnect:
            return


@router.websocket("/ws/rider")
async def rider_stream(
    websocket: WebSocket,
    token: Annotated[str, Query()],
    # As above: authenticate off raw config, then read the operator-tunable
    # offer TTL below, once the connection is known to be legitimate.
    settings: Annotated[Settings, Depends(get_settings)],
    broadcaster: Annotated[DeliveryBroadcaster, Depends(get_broadcaster)],
    session_factory: Annotated[
        async_sessionmaker[AsyncSession], Depends(get_session_factory)
    ],
) -> None:
    """Stream job offers (and other rider-directed events) to an online rider.

    The rider subscribes to their own ``rider:{user_id}`` channel; dispatch publishes
    offers here. An offer created *before* this connection was open (the rider was
    briefly offline, or reconnecting) is replayed once on connect, so a momentary drop
    doesn't cost the rider the offer — only one can ever be outstanding for a rider at
    a time, so there is at most one to replay. One already timed out is not replayed
    (the offer store's TTL means it simply won't be found).
    """
    try:
        subject = decode_token(token, settings)
        user_id = _uuid.UUID(subject)
    except Exception:  # noqa: BLE001 - reject the handshake on any auth failure
        await websocket.close(code=4401)
        return

    await websocket.accept()

    if redis_enabled():
        async with session_factory() as session:
            deadline_s = (await load_runtime_settings(session)).dispatch_deadline_s
        offers = OfferStore(get_redis(), state_ttl_s=deadline_s + 60)
        pending_offer = await offers.get_rider_offer(user_id)
        if pending_offer is not None:
            await websocket.send_json(pending_offer)

    async with broadcaster.subscribe_channel(rider_channel(user_id)) as queue:
        try:
            while True:
                event = await queue.get()
                await websocket.send_json(event)
        except WebSocketDisconnect:
            return
