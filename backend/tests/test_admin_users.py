"""Admin console: the customer (sender) roster, and what a suspension does.

The user surface mirrors the driver one — guarded by ``X-Admin-Key``, searchable
and paged — but judges an account on its order history rather than documents, so
these tests seed orders in several states and assert the derived stats. The
second half covers the part a driver ban never needed: a suspended sender is
turned away at sign-in and at booking.
"""
from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.modules.deliveries.models import Delivery
from app.modules.enums import DeliveryStatus
from app.modules.users.models import User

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
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _named_sender(
    client: AsyncClient, phone: str, name: str
) -> tuple[dict[str, str], uuid.UUID]:
    headers = await _auth(client, phone)
    resp = await client.patch("/api/v1/users/me", headers=headers, json={"name": name})
    assert resp.status_code == 200, resp.text
    return headers, uuid.UUID(resp.json()["id"])


async def _become_rider(client: AsyncClient, headers: dict[str, str]) -> uuid.UUID:
    resp = await client.patch(
        "/api/v1/users/me", headers=headers, json={"role": "rider", "name": "Kofi"}
    )
    assert resp.status_code == 200, resp.text
    return uuid.UUID(resp.json()["id"])


async def _book(client: AsyncClient, headers: dict[str, str]) -> uuid.UUID:
    resp = await client.post("/api/v1/deliveries", json=_BOOKING, headers=headers)
    assert resp.status_code == 201, resp.text
    return uuid.UUID(resp.json()["id"])


async def _set_status(
    sessionmaker: async_sessionmaker[AsyncSession],
    delivery_id: uuid.UUID,
    status: DeliveryStatus,
) -> None:
    """Force a delivery into a terminal state (skips the dispatch flow)."""
    async with sessionmaker() as session:
        delivery = await session.get(Delivery, delivery_id)
        assert delivery is not None
        delivery.status = status
        await session.commit()


async def _ban_directly(
    sessionmaker: async_sessionmaker[AsyncSession], user_id: uuid.UUID
) -> None:
    """Suspend an account without going through the console — for the tests that
    are about what a ban *does*, not how it is applied."""
    async with sessionmaker() as session:
        user = await session.get(User, user_id)
        assert user is not None
        user.is_banned = True
        user.ban_reason = "Fraudulent orders."
        await session.commit()


# --- Auth guard -----------------------------------------------------------


async def test_user_roster_requires_the_admin_key(
    client: AsyncClient, _admin_key: None
) -> None:
    resp = await client.get("/api/v1/admin/users", headers={"X-Admin-Key": "nope"})
    assert resp.status_code == 403


# --- Roster ---------------------------------------------------------------


async def test_roster_lists_senders_and_excludes_riders(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    rider_headers = await _auth(client, "+233201112222")
    rider_id = await _become_rider(client, rider_headers)

    resp = await client.get("/api/v1/admin/users", headers=_ADMIN)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] == 1
    ids = {item["user_id"] for item in body["items"]}
    assert str(rider_id) not in ids


async def test_search_matches_name_and_phone_with_a_consistent_total(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    await _named_sender(client, "+233201112222", "Akosua Boateng")
    await _named_sender(client, "+233203334444", "Yaw Darko")

    by_name = await client.get(
        "/api/v1/admin/users", headers=_ADMIN, params={"q": "akosua"}
    )
    assert by_name.json()["total"] == 1
    assert by_name.json()["items"][0]["name"] == "Akosua Boateng"

    by_phone = await client.get(
        "/api/v1/admin/users", headers=_ADMIN, params={"q": "3334444"}
    )
    assert by_phone.json()["total"] == 1
    assert by_phone.json()["items"][0]["name"] == "Yaw Darko"

    # The total must describe the same filtered set as the page, or the pager lies.
    everyone = await client.get("/api/v1/admin/users", headers=_ADMIN)
    assert everyone.json()["total"] == 3
    assert len(everyone.json()["items"]) == 3


async def test_roster_pages_without_losing_the_total(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    for i in range(3):
        await _auth(client, f"+23320111{i}{i}{i}{i}")

    first = await client.get(
        "/api/v1/admin/users", headers=_ADMIN, params={"limit": 2, "offset": 0}
    )
    second = await client.get(
        "/api/v1/admin/users", headers=_ADMIN, params={"limit": 2, "offset": 2}
    )
    assert first.json()["total"] == second.json()["total"] == 4
    assert len(first.json()["items"]) == 2
    assert len(second.json()["items"]) == 2
    assert not {i["user_id"] for i in first.json()["items"]} & {
        i["user_id"] for i in second.json()["items"]
    }


async def test_banned_filter_is_applied_server_side(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    _admin_key: None,
) -> None:
    _headers, banned_id = await _named_sender(client, "+233201112222", "Kwesi Banned")
    await _ban_directly(sessionmaker, banned_id)

    banned = await client.get(
        "/api/v1/admin/users", headers=_ADMIN, params={"banned": True}
    )
    assert banned.json()["total"] == 1
    assert banned.json()["items"][0]["user_id"] == str(banned_id)

    active = await client.get(
        "/api/v1/admin/users", headers=_ADMIN, params={"banned": False}
    )
    assert active.json()["total"] == 1
    assert active.json()["items"][0]["user_id"] != str(banned_id)


# --- Order stats ----------------------------------------------------------


async def test_roster_counts_orders_and_sums_spend(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    _admin_key: None,
) -> None:
    delivered = await _book(client, auth_headers)
    cancelled = await _book(client, auth_headers)
    await _book(client, auth_headers)  # still pending
    await _set_status(sessionmaker, delivered, DeliveryStatus.DELIVERED)
    await _set_status(sessionmaker, cancelled, DeliveryStatus.CANCELLED)

    resp = await client.get("/api/v1/admin/users", headers=_ADMIN)
    row = resp.json()["items"][0]
    assert row["total_orders"] == 3
    assert row["completed_orders"] == 1
    assert row["cancelled_orders"] == 1
    assert row["active_orders"] == 0
    assert row["total_spend"] > 0
    # Spend counts delivered orders only, not the pending or cancelled ones.
    async with sessionmaker() as session:
        fare = (
            await session.execute(select(Delivery.total_fare).where(Delivery.id == delivered))
        ).scalar_one()
    assert row["total_spend"] == pytest.approx(round(fare, 2))
    # One cancelled out of two *finished* orders — the pending one is excluded.
    assert row["cancellation_rate"] == pytest.approx(0.5)
    assert row["last_order_at"] is not None


async def test_a_user_with_no_orders_reads_as_zero_not_an_error(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    resp = await client.get("/api/v1/admin/users", headers=_ADMIN)
    row = resp.json()["items"][0]
    assert row["total_orders"] == 0
    assert row["total_spend"] == 0
    assert row["cancellation_rate"] == 0
    assert row["last_order_at"] is None


# --- Detail ---------------------------------------------------------------


async def test_detail_returns_recent_orders_masked_momo_and_device_hints(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    _admin_key: None,
) -> None:
    me = await client.get("/api/v1/users/me", headers=auth_headers)
    user_id = me.json()["id"]
    await _book(client, auth_headers)
    await client.post(
        "/api/v1/payment-methods",
        headers=auth_headers,
        json={
            "provider": "mtn",
            "phone": "+233241234567",
            "account_name": "Ama Owner",
            "is_default": True,
        },
    )
    await client.post(
        "/api/v1/devices/register",
        headers=auth_headers,
        json={"token": "fcm-token-abcdefghijklmnop", "platform": "android"},
    )

    resp = await client.get(f"/api/v1/admin/users/{user_id}", headers=_ADMIN)
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert len(body["recent_orders"]) == 1
    assert body["recent_orders"][0]["pickup_address"] == _BOOKING["pickup_address"]
    assert body["recent_orders"][0]["rider_name"] is None

    method = body["payment_methods"][0]
    assert method["is_default"] is True
    # The console shows enough to recognise the account, never enough to use it.
    assert method["masked_phone"] == "+233•••••4567"
    assert "paystack_recipient_code" not in method

    device = body["devices"][0]
    assert device["platform"] == "android"
    assert device["token_hint"] == "fcm-toke…"
    assert "fcm-token-abcdefghijklmnop" not in resp.text


async def test_detail_rejects_a_rider_id(
    client: AsyncClient, _admin_key: None
) -> None:
    rider_headers = await _auth(client, "+233201112222")
    rider_id = await _become_rider(client, rider_headers)

    resp = await client.get(f"/api/v1/admin/users/{rider_id}", headers=_ADMIN)
    assert resp.status_code == 404


async def test_detail_404s_on_an_unknown_id(
    client: AsyncClient, _admin_key: None
) -> None:
    resp = await client.get(f"/api/v1/admin/users/{uuid.uuid4()}", headers=_ADMIN)
    assert resp.status_code == 404


# --- Moderation -----------------------------------------------------------


async def test_ban_and_unban_a_user_keeping_the_log(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    me = await client.get("/api/v1/users/me", headers=auth_headers)
    user_id = me.json()["id"]

    banned = await client.post(
        f"/api/v1/admin/users/{user_id}/ban",
        headers=_ADMIN,
        json={"reason": "Chargeback fraud."},
    )
    assert banned.status_code == 200, banned.text
    assert banned.json()["is_banned"] is True
    assert banned.json()["ban_reason"] == "Chargeback fraud."
    assert banned.json()["banned_at"] is not None

    lifted = await client.post(
        f"/api/v1/admin/users/{user_id}/unban", headers=_ADMIN
    )
    assert lifted.json()["is_banned"] is False
    assert lifted.json()["ban_reason"] is None

    # Unbanning clears the state but never the record of what happened.
    history = await client.get(
        f"/api/v1/admin/users/{user_id}/moderation", headers=_ADMIN
    )
    actions = [event["action"] for event in history.json()]
    assert actions == ["unban", "ban"]
    assert history.json()[1]["reason"] == "Chargeback fraud."
    assert history.json()[1]["actor"] != ""


async def test_banning_a_rider_through_the_user_route_is_refused(
    client: AsyncClient, _admin_key: None
) -> None:
    # The two rosters are disjoint on purpose: banning a rider here would skip
    # knocking them offline, which ``ban_driver`` does.
    rider_headers = await _auth(client, "+233201112222")
    rider_id = await _become_rider(client, rider_headers)

    resp = await client.post(
        f"/api/v1/admin/users/{rider_id}/ban", headers=_ADMIN, json={"reason": "x"}
    )
    assert resp.status_code == 404


async def test_banning_a_sender_through_the_driver_route_is_refused(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    me = await client.get("/api/v1/users/me", headers=auth_headers)
    resp = await client.post(
        f"/api/v1/admin/drivers/{me.json()['id']}/ban",
        headers=_ADMIN,
        json={"reason": "x"},
    )
    assert resp.status_code == 404


async def test_overview_counts_banned_accounts_and_signups_today(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    before = await client.get("/api/v1/admin/overview", headers=_ADMIN)
    assert before.json()["banned_users"] == 0
    assert before.json()["new_users_today"] == 1

    me = await client.get("/api/v1/users/me", headers=auth_headers)
    await client.post(
        f"/api/v1/admin/users/{me.json()['id']}/ban", headers=_ADMIN, json={}
    )

    after = await client.get("/api/v1/admin/overview", headers=_ADMIN)
    assert after.json()["banned_users"] == 1
    assert after.json()["total_senders"] == 1


# --- What a suspension actually does --------------------------------------


async def test_a_banned_user_cannot_sign_in(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    me = await client.get("/api/v1/users/me", headers=auth_headers)
    await _ban_directly(sessionmaker, uuid.UUID(me.json()["id"]))

    phone = me.json()["phone"]
    await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    resp = await client.post(
        "/api/v1/auth/otp/verify", json={"phone": phone, "code": "000000"}
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["details"]["reason"] == "banned"


async def test_a_banned_user_holding_a_valid_token_cannot_book(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    # The token was minted before the ban and stays valid until it expires —
    # the booking gate is what closes that window.
    me = await client.get("/api/v1/users/me", headers=auth_headers)
    await _ban_directly(sessionmaker, uuid.UUID(me.json()["id"]))

    resp = await client.post(
        "/api/v1/deliveries", json=_BOOKING, headers=auth_headers
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["details"]["reason"] == "banned"


async def test_unbanning_lets_the_user_sign_in_and_book_again(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    me = await client.get("/api/v1/users/me", headers=auth_headers)
    user_id, phone = me.json()["id"], me.json()["phone"]
    await client.post(f"/api/v1/admin/users/{user_id}/ban", headers=_ADMIN, json={})
    await client.post(f"/api/v1/admin/users/{user_id}/unban", headers=_ADMIN)

    fresh = await _auth(client, phone)
    resp = await client.post("/api/v1/deliveries", json=_BOOKING, headers=fresh)
    assert resp.status_code == 201, resp.text
