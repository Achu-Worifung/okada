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

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import get_session_factory
from app.core.security import decode_token
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.tracking.broadcaster import (
    DeliveryBroadcaster,
    get_broadcaster,
    rider_channel,
)

router = APIRouter(tags=["tracking"])


@router.websocket("/track/{delivery_id}")
async def track_delivery(
    websocket: WebSocket,
    delivery_id: uuid.UUID,
    token: Annotated[str, Query()],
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
    settings: Annotated[Settings, Depends(get_settings)],
    broadcaster: Annotated[DeliveryBroadcaster, Depends(get_broadcaster)],
) -> None:
    """Stream job offers (and other rider-directed events) to an online rider.

    The rider subscribes to their own ``rider:{user_id}`` channel; dispatch publishes
    offers here. Offers made while disconnected are missed by design — the offer
    timeout re-dispatches, and FCM (when configured) covers the backgrounded case.
    """
    try:
        subject = decode_token(token, settings)
        user_id = _uuid.UUID(subject)
    except Exception:  # noqa: BLE001 - reject the handshake on any auth failure
        await websocket.close(code=4401)
        return

    await websocket.accept()
    async with broadcaster.subscribe_channel(rider_channel(user_id)) as queue:
        # Subscribe first, then replay any offer still outstanding for this rider
        # so one that landed a moment before connect isn't lost (the subscribe
        # ordering means a concurrently-published offer is never dropped either).
        await _replay_pending_offer(websocket, user_id, settings)
        try:
            while True:
                event = await queue.get()
                await websocket.send_json(event)
        except WebSocketDisconnect:
            return


async def _replay_pending_offer(
    websocket: WebSocket, user_id: uuid.UUID, settings: Settings
) -> None:
    """Best-effort resend of the rider's outstanding offer on (re)connect.

    Only meaningful when Redis backs the offer store; without it dispatch never
    ran, so there's nothing to replay. Never raises into the socket loop.
    """
    from app.core.redis import get_redis, redis_enabled
    from app.modules.dispatch.offer_store import OfferStore

    if not redis_enabled():
        return
    try:
        store = OfferStore(get_redis(), state_ttl_s=settings.dispatch_deadline_s + 60)
        pending = await store.get_rider_offer(user_id)
        if pending is not None:
            await websocket.send_json(pending)
    except Exception:  # noqa: BLE001 - replay must never break the connection
        return
