"""Device-token registration and the push notification service."""
from __future__ import annotations

import uuid
from types import SimpleNamespace

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.enums import DeliveryStatus
from app.modules.notifications.repository import DeviceTokenRepository
from app.modules.notifications.service import NotificationService

_BOOKING = {
    "pickup_address": "Osu, Accra",
    "pickup_lat": 5.5560,
    "pickup_lng": -0.1820,
    "dropoff_address": "East Legon, Accra",
    "dropoff_lat": 5.6360,
    "dropoff_lng": -0.1530,
    "package_size": "small",
    "recipient_name": "Ama",
    "recipient_phone": "+233209876543",
    "payment_method": "cash",
}


class _RecordingSender:
    def __init__(self) -> None:
        self.calls: list[tuple[list[str], str, dict]] = []
        self.channels: list[str | None] = []

    async def send(
        self, tokens, *, title, body, data=None, android_channel_id=None
    ) -> None:
        self.calls.append((tokens, title, data or {}))
        self.channels.append(android_channel_id)


async def test_register_is_idempotent_per_token(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    first = await client.post(
        "/api/v1/devices/register",
        json={"token": "tok-1", "platform": "android"},
        headers=auth_headers,
    )
    assert first.status_code == 204, first.text
    # Re-registering the same token updates it in place rather than duplicating.
    again = await client.post(
        "/api/v1/devices/register",
        json={"token": "tok-1", "platform": "ios"},
        headers=auth_headers,
    )
    assert again.status_code == 204

    invalid = await client.post(
        "/api/v1/devices/register",
        json={"token": "tok-2", "platform": "nokia"},
        headers=auth_headers,
    )
    assert invalid.status_code == 422  # platform not in {android,ios,web}


async def test_notify_status_pushes_to_the_sender(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    await client.post(
        "/api/v1/devices/register",
        json={"token": "tok-1", "platform": "android"},
        headers=auth_headers,
    )
    created = (
        await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    ).json()
    sender_id = uuid.UUID(created["sender_id"])

    async with sessionmaker() as session:
        repo = DeviceTokenRepository(session)
        assert await repo.tokens_for_user(sender_id) == ["tok-1"]

        sender = _RecordingSender()
        service = NotificationService(repo, sender)
        delivery = SimpleNamespace(
            id=uuid.uuid4(), sender_id=sender_id, status=DeliveryStatus.ACCEPTED
        )
        await service.notify_status(delivery)

    assert sender.calls
    tokens, title, data = sender.calls[0]
    assert tokens == ["tok-1"]
    assert data["status"] == "accepted"
    assert data["type"] == "status"
    assert sender.channels[0] == "delivery_updates"


async def test_notify_offer_uses_the_high_priority_channel(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    await client.post(
        "/api/v1/devices/register",
        json={"token": "tok-rider", "platform": "android"},
        headers=auth_headers,
    )
    me = (await client.get("/api/v1/users/me", headers=auth_headers)).json()
    rider_id = uuid.UUID(me["id"])

    async with sessionmaker() as session:
        repo = DeviceTokenRepository(session)
        sender = _RecordingSender()
        service = NotificationService(repo, sender)
        delivery = SimpleNamespace(
            id=uuid.uuid4(), pickup_address="Osu, Accra", total_fare=25.0
        )
        await service.notify_offer(rider_id, delivery)

    assert sender.calls
    tokens, _, data = sender.calls[0]
    assert tokens == ["tok-rider"]
    assert data["type"] == "offer"
    assert data["channel"] == "delivery_offers"
    assert sender.channels[0] == "delivery_offers"
