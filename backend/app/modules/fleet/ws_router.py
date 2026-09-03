"""The console board's live channel.

A separate router from :mod:`app.modules.fleet.console_router` for one
structural reason: that router declares a session dependency on every route, and
a WebSocket handshake carries no ``Authorization`` header to satisfy it. Mixing
the two would mean weakening the guard on fifteen HTTP routes to accommodate one
socket, which is exactly the sort of trade that ends badly.

The board cannot poll. Sixty riders heartbeating every few seconds is sixty
positions a second, and a dispatcher watching a map wants the dot to move, not to
jump every fifteen seconds. So the whole fleet gets one channel — see
``fleet_channel`` in :mod:`app.modules.tracking.broadcaster` — carrying rider
positions and job events for that tenant and nobody else's.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect

from app.core.redis import get_redis, redis_enabled
from app.modules.fleet.ws_tickets import WsTicketStore
from app.modules.tracking.broadcaster import (
    DeliveryBroadcaster,
    fleet_channel,
    get_broadcaster,
)

router = APIRouter(tags=["fleet console"])


@router.websocket("/fleet/ws")
async def fleet_stream(
    websocket: WebSocket,
    ticket: Annotated[str, Query()],
    broadcaster: Annotated[DeliveryBroadcaster, Depends(get_broadcaster)],
) -> None:
    """Stream this fleet's rider positions and job events to the board.

    Authenticated by a single-use ticket minted over HTTP
    (``POST /fleet/ws-ticket``), never by the session token itself — see
    :mod:`app.modules.fleet.ws_tickets`.

    Spending the ticket also binds the tenant, which must happen before
    ``fleet_channel()`` is built: the channel name carries the fleet, so a
    socket that subscribed without binding would be listening to the founding
    fleet's traffic.
    """
    if not redis_enabled():
        # Tickets live in Redis; without it there is no way to authenticate this
        # handshake, and letting it through unauthenticated is not the fallback.
        await websocket.close(code=4401)
        return

    fleet_user_id = await WsTicketStore(get_redis()).spend(ticket)
    if fleet_user_id is None:
        # Unknown, already spent, expired and malformed are one answer. A caller
        # learns whether their ticket worked, and nothing else.
        await websocket.close(code=4401)
        return

    await websocket.accept()

    # No history replay, unlike the tracking socket. The board's first paint
    # comes from ``GET /fleet/board``, which is a consistent snapshot of both
    # riders and jobs; replaying a partial event log on top of it would only
    # give the dispatcher two versions of the same second.
    async with broadcaster.subscribe_channel(fleet_channel()) as queue:
        try:
            while True:
                await websocket.send_json(await queue.get())
        except WebSocketDisconnect:
            return
