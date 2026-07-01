"""Tests for the realtime tracking layer.

The broadcaster fan-out (the mechanism the WebSocket endpoint forwards) is tested
directly and deterministically; the endpoint's auth guard is tested via the
Starlette test client. The full WebSocket happy-path is exercised in the manual
end-to-end verification (see README).
"""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import app
from app.modules.tracking.broadcaster import DeliveryBroadcaster


async def test_broadcaster_fans_out_events() -> None:
    broadcaster = DeliveryBroadcaster()
    delivery_id = uuid.uuid4()

    async with broadcaster.subscribe(delivery_id) as queue:
        await broadcaster.publish(delivery_id, {"status": "accepted"})
        event = await queue.get()
    assert event == {"status": "accepted"}


async def test_broadcaster_isolates_deliveries() -> None:
    broadcaster = DeliveryBroadcaster()
    a, b = uuid.uuid4(), uuid.uuid4()

    async with broadcaster.subscribe(a) as queue_a:
        await broadcaster.publish(b, {"status": "in_transit"})
        assert queue_a.empty()


def test_ws_rejects_invalid_token() -> None:
    with TestClient(app) as test_client:  # noqa: SIM117
        with pytest.raises(WebSocketDisconnect):
            with test_client.websocket_connect(
                f"/api/v1/track/{uuid.uuid4()}?token=not-a-real-token"
            ):
                pass
