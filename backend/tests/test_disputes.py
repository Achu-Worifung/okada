"""Rider disputes and rider bans.

A sender opens a dispute about the rider on one of their deliveries; an operator
triages it from the admin console and can ban the rider. Bans keep a rider from
going online (and so from being dispatched or accepting offers).

Getting a delivery into a *disputable* state (a rider assigned) normally takes
the whole dispatch pipeline, so these tests seed the rider link directly via the
session fixture and drive everything else through the HTTP API.
"""
from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.modules.deliveries.models import Delivery
from app.modules.enums import DeliveryStatus

_ADMIN = {"X-Admin-Key": "test-admin-key"}

_BOOKING = {
    "pickup_address": "Osu — Oxford Street, Accra",
    "pickup_lat": 5.5560,
    "pickup_lng": -0.1820,
    "dropoff_address": "East Legon — A&C Mall, Accra",
    "dropoff_lat": 5.6360,
    "dropoff_lng": -0.1530,
    "package_size": "small",
    "recipient_name": "Ama Mensah",
    "recipient_phone": "+233209876543",
    "payment_method": "cash",
}


@pytest.fixture
def _admin_key(monkeypatch: pytest.MonkeyPatch):
    get_settings.cache_clear()
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")
    yield
    get_settings.cache_clear()


async def _auth(client: AsyncClient, phone: str) -> dict[str, str]:
    await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    resp = await client.post(
        "/api/v1/auth/otp/verify", json={"phone": phone, "code": "000000"}
    )
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _make_rider(client: AsyncClient, phone: str) -> tuple[dict[str, str], uuid.UUID]:
    headers = await _auth(client, phone)
    resp = await client.patch(
        "/api/v1/users/me", headers=headers, json={"role": "rider", "name": "Kofi Rider"}
    )
    assert resp.status_code == 200, resp.text
    return headers, uuid.UUID(resp.json()["id"])


async def _assign_rider(
    sessionmaker: async_sessionmaker[AsyncSession],
    delivery_id: uuid.UUID,
    rider_id: uuid.UUID,
    *,
    status: DeliveryStatus = DeliveryStatus.DELIVERED,
) -> None:
    """Pin a rider onto a delivery and set its status (skips the dispatch flow)."""
    async with sessionmaker() as session:
        delivery = await session.get(Delivery, delivery_id)
        assert delivery is not None
        delivery.rider_id = rider_id
        delivery.status = status
        await session.commit()


async def _book(client: AsyncClient, headers: dict[str, str]) -> uuid.UUID:
    resp = await client.post("/api/v1/deliveries", json=_BOOKING, headers=headers)
    assert resp.status_code == 201, resp.text
    return uuid.UUID(resp.json()["id"])


# --- Filing a dispute (sender) -------------------------------------------


async def test_open_dispute_against_rider(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    _rider_headers, rider_id = await _make_rider(client, "+233201112222")
    delivery_id = await _book(client, auth_headers)
    await _assign_rider(sessionmaker, delivery_id, rider_id)

    resp = await client.post(
        "/api/v1/disputes",
        headers=auth_headers,
        json={
            "delivery_id": str(delivery_id),
            "reason": "damaged",
            "description": "The box was crushed and the contents broken.",
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "open"
    assert body["rider_id"] == str(rider_id)
    assert body["reason"] == "damaged"

    # It shows up in the sender's own list.
    mine = await client.get("/api/v1/disputes", headers=auth_headers)
    assert mine.status_code == 200
    assert [d["id"] for d in mine.json()] == [body["id"]]


async def test_cannot_dispute_someone_elses_delivery(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    _rider_headers, rider_id = await _make_rider(client, "+233201112233")
    delivery_id = await _book(client, auth_headers)
    await _assign_rider(sessionmaker, delivery_id, rider_id)

    other = await _auth(client, "+233209998888")
    resp = await client.post(
        "/api/v1/disputes",
        headers=other,
        json={
            "delivery_id": str(delivery_id),
            "reason": "late",
            "description": "not my order",
        },
    )
    assert resp.status_code == 403, resp.text


async def test_cannot_dispute_delivery_with_no_rider(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    delivery_id = await _book(client, auth_headers)  # PENDING, no rider yet
    resp = await client.post(
        "/api/v1/disputes",
        headers=auth_headers,
        json={
            "delivery_id": str(delivery_id),
            "reason": "other",
            "description": "no rider assigned",
        },
    )
    assert resp.status_code == 409, resp.text


async def test_duplicate_dispute_rejected(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    _rider_headers, rider_id = await _make_rider(client, "+233201112244")
    delivery_id = await _book(client, auth_headers)
    await _assign_rider(sessionmaker, delivery_id, rider_id)

    payload = {
        "delivery_id": str(delivery_id),
        "reason": "rude_behaviour",
        "description": "was rude on the phone",
    }
    first = await client.post("/api/v1/disputes", headers=auth_headers, json=payload)
    assert first.status_code == 201
    second = await client.post("/api/v1/disputes", headers=auth_headers, json=payload)
    assert second.status_code == 409, second.text


# --- Admin triage ---------------------------------------------------------


async def test_admin_lists_and_resolves_dispute(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    _admin_key: None,
) -> None:
    _rider_headers, rider_id = await _make_rider(client, "+233201113344")
    delivery_id = await _book(client, auth_headers)
    await _assign_rider(sessionmaker, delivery_id, rider_id)
    opened = await client.post(
        "/api/v1/disputes",
        headers=auth_headers,
        json={
            "delivery_id": str(delivery_id),
            "reason": "lost",
            "description": "package never arrived",
        },
    )
    dispute_id = opened.json()["id"]

    # The admin list carries the joined context and an open-count.
    listing = await client.get("/api/v1/admin/disputes", headers=_ADMIN)
    assert listing.status_code == 200, listing.text
    page = listing.json()
    assert page["total"] == 1
    assert page["open_total"] == 1
    row = page["items"][0]
    assert row["rider_id"] == str(rider_id)
    assert row["pickup_address"] == _BOOKING["pickup_address"]
    assert row["rider_banned"] is False

    # Overview surfaces the open-dispute badge count.
    overview = await client.get("/api/v1/admin/overview", headers=_ADMIN)
    assert overview.json()["open_disputes"] == 1

    # Dismiss it (no ban).
    resolved = await client.post(
        f"/api/v1/admin/disputes/{dispute_id}/resolve",
        headers=_ADMIN,
        json={"status": "dismissed", "note": "No fault found"},
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "dismissed"
    assert resolved.json()["resolution_note"] == "No fault found"

    # A resolved dispute can't be resolved again.
    again = await client.post(
        f"/api/v1/admin/disputes/{dispute_id}/resolve",
        headers=_ADMIN,
        json={"status": "resolved"},
    )
    assert again.status_code == 409, again.text

    # Open count is back to zero.
    overview2 = await client.get("/api/v1/admin/overview", headers=_ADMIN)
    assert overview2.json()["open_disputes"] == 0


async def test_resolve_with_ban_bans_the_rider(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    _admin_key: None,
) -> None:
    rider_headers, rider_id = await _make_rider(client, "+233201114455")
    delivery_id = await _book(client, auth_headers)
    await _assign_rider(sessionmaker, delivery_id, rider_id)
    opened = await client.post(
        "/api/v1/disputes",
        headers=auth_headers,
        json={
            "delivery_id": str(delivery_id),
            "reason": "unsafe_riding",
            "description": "drove on the wrong side of the road",
        },
    )
    dispute_id = opened.json()["id"]

    resolved = await client.post(
        f"/api/v1/admin/disputes/{dispute_id}/resolve",
        headers=_ADMIN,
        json={"status": "resolved", "note": "Confirmed", "ban_rider": True},
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["rider_banned"] is True

    # The driver row reflects the ban.
    driver = await client.get(f"/api/v1/admin/drivers/{rider_id}", headers=_ADMIN)
    assert driver.json()["is_banned"] is True

    # The banned rider can't go online.
    online = await client.post(
        "/api/v1/riders/online",
        headers=rider_headers,
        json={"is_online": True, "current_lat": 5.556, "current_lng": -0.182},
    )
    assert online.status_code == 403, online.text
    assert online.json()["error"]["details"]["reason"] == "banned"


# --- Ban / unban directly -------------------------------------------------


async def test_admin_ban_then_unban(
    client: AsyncClient, _admin_key: None
) -> None:
    rider_headers, rider_id = await _make_rider(client, "+233201115566")

    ban = await client.post(
        f"/api/v1/admin/drivers/{rider_id}/ban",
        headers=_ADMIN,
        json={"reason": "Repeated no-shows"},
    )
    assert ban.status_code == 200, ban.text
    assert ban.json()["is_banned"] is True
    assert ban.json()["ban_reason"] == "Repeated no-shows"

    blocked = await client.post(
        "/api/v1/riders/online",
        headers=rider_headers,
        json={"is_online": True, "current_lat": 5.556, "current_lng": -0.182},
    )
    assert blocked.status_code == 403

    unban = await client.post(
        f"/api/v1/admin/drivers/{rider_id}/unban", headers=_ADMIN
    )
    assert unban.status_code == 200, unban.text
    assert unban.json()["is_banned"] is False

    # Going offline is always allowed even while banned.
    reban = await client.post(
        f"/api/v1/admin/drivers/{rider_id}/ban", headers=_ADMIN, json={}
    )
    assert reban.status_code == 200
    offline = await client.post(
        "/api/v1/riders/online",
        headers=rider_headers,
        json={"is_online": False},
    )
    assert offline.status_code == 200, offline.text


async def test_ban_nonexistent_driver_404(
    client: AsyncClient, _admin_key: None
) -> None:
    resp = await client.post(
        f"/api/v1/admin/drivers/{uuid.uuid4()}/ban", headers=_ADMIN, json={}
    )
    assert resp.status_code == 404
