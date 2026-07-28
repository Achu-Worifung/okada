"""Tests for in-trip masked calling.

The call flow runs through the HTTP API against the fake telephony provider, so
the whole path — participant authorization, allowed pairings, session reuse,
number masking, teardown on completion, the dispute log and the provider webhook
— is exercised offline. The fake provider masks every leg with a single fixed
placeholder number, so "the caller got a masked number, not the real one" is
asserted by checking the real numbers never appear in a response.
"""
from __future__ import annotations

import uuid

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.modules.calls.models import CallSession
from app.modules.dispatch.factory import build_dispatch_service
from app.modules.riders.location_store import RiderLocationStore
from app.modules.users.repository import UserRepository
from app.providers.telephony.fake import _FAKE_PROXY
from tests.conftest import DEV_CODE, TEST_PHONE

PICKUP_LAT, PICKUP_LNG = 5.5560, -0.1820
RIDER_PHONE = "+233201112222"
OTHER_PHONE = "+233209990000"
RECIPIENT_PHONE = "+233209876543"  # matches _BOOKING below

_BOOKING = {
    "pickup_address": "Osu — Oxford Street, Accra",
    "pickup_lat": PICKUP_LAT,
    "pickup_lng": PICKUP_LNG,
    "dropoff_address": "East Legon — A&C Mall, Accra",
    "dropoff_lat": 5.6360,
    "dropoff_lng": -0.1530,
    "package_size": "small",
    "recipient_name": "Ama Mensah",
    "recipient_phone": RECIPIENT_PHONE,
    "payment_method": "cash",
}


async def _auth(client: AsyncClient, phone: str) -> dict[str, str]:
    await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    res = await client.post(
        "/api/v1/auth/otp/verify", json={"phone": phone, "code": DEV_CODE}
    )
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


async def _user_id(sessionmaker: async_sessionmaker[AsyncSession], phone: str) -> uuid.UUID:
    async with sessionmaker() as session:
        user = await UserRepository(session).get_by_phone(phone)
        assert user is not None
        return user.id


async def _active_delivery_with_rider(
    client: AsyncClient,
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
    sender_headers: dict[str, str],
    rider_id: uuid.UUID,
) -> uuid.UUID:
    """Book a delivery (as the sender) and drive it to ACCEPTED with ``rider_id``."""
    settings = get_settings()
    created = (
        await client.post("/api/v1/deliveries", json=_BOOKING, headers=sender_headers)
    ).json()
    did = uuid.UUID(created["id"])
    store = RiderLocationStore(fake_redis, presence_ttl_s=settings.rider_presence_ttl_s)
    await store.heartbeat(rider_id, PICKUP_LAT, PICKUP_LNG)

    class _Rec:
        def enqueue_dispatch(self, *a, **k) -> None: ...
        def schedule_timeout(self, *a, **k) -> None: ...

    async with sessionmaker() as session:
        svc = build_dispatch_service(session, fake_redis, settings, _Rec())
        await svc.dispatch(did)
        await svc.accept(did, rider_id)
        await session.commit()
    return did


async def _session_row(
    sessionmaker: async_sessionmaker[AsyncSession], did: uuid.UUID
) -> CallSession:
    async with sessionmaker() as session:
        result = await session.execute(
            select(CallSession).where(CallSession.delivery_id == did)
        )
        row = result.scalars().first()
        assert row is not None
        return row


# ----- authorization + masking ----------------------------------------------


async def test_sender_can_call_rider_with_masked_number(
    client: AsyncClient, auth_headers, fake_redis, sessionmaker
) -> None:
    rider_headers = await _auth(client, RIDER_PHONE)  # noqa: F841 - creates the user
    rider_id = await _user_id(sessionmaker, RIDER_PHONE)
    did = await _active_delivery_with_rider(
        client, fake_redis, sessionmaker, auth_headers, rider_id
    )

    res = await client.post(
        f"/api/v1/deliveries/{did}/call", json={"target": "rider"}, headers=auth_headers
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["dial_number"] == _FAKE_PROXY
    assert body["target"] == "rider"
    # Privacy: the rider's real number is never handed to the caller.
    assert RIDER_PHONE not in res.text


async def test_rider_can_call_recipient_with_masked_number(
    client: AsyncClient, auth_headers, fake_redis, sessionmaker
) -> None:
    rider_headers = await _auth(client, RIDER_PHONE)
    rider_id = await _user_id(sessionmaker, RIDER_PHONE)
    did = await _active_delivery_with_rider(
        client, fake_redis, sessionmaker, auth_headers, rider_id
    )

    res = await client.post(
        f"/api/v1/deliveries/{did}/call",
        json={"target": "recipient"},
        headers=rider_headers,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["dial_number"] == _FAKE_PROXY
    assert body["target_label"] == _BOOKING["recipient_name"]
    # Privacy: the recipient's real number is never handed to the rider.
    assert RECIPIENT_PHONE not in res.text


async def test_rider_can_call_sender(
    client: AsyncClient, auth_headers, fake_redis, sessionmaker
) -> None:
    rider_headers = await _auth(client, RIDER_PHONE)
    rider_id = await _user_id(sessionmaker, RIDER_PHONE)
    did = await _active_delivery_with_rider(
        client, fake_redis, sessionmaker, auth_headers, rider_id
    )
    res = await client.post(
        f"/api/v1/deliveries/{did}/call",
        json={"target": "sender"},
        headers=rider_headers,
    )
    assert res.status_code == 200, res.text
    assert TEST_PHONE not in res.text


async def test_sender_cannot_call_recipient(
    client: AsyncClient, auth_headers, fake_redis, sessionmaker
) -> None:
    """Only rider↔sender and rider↔recipient are allowed pairings."""
    await _auth(client, RIDER_PHONE)  # register the rider user
    rider_id = await _user_id(sessionmaker, RIDER_PHONE)
    did = await _active_delivery_with_rider(
        client, fake_redis, sessionmaker, auth_headers, rider_id
    )
    res = await client.post(
        f"/api/v1/deliveries/{did}/call",
        json={"target": "recipient"},
        headers=auth_headers,
    )
    assert res.status_code == 403, res.text


async def test_non_participant_cannot_call(
    client: AsyncClient, auth_headers, fake_redis, sessionmaker
) -> None:
    rider_headers = await _auth(client, RIDER_PHONE)  # noqa: F841
    rider_id = await _user_id(sessionmaker, RIDER_PHONE)
    did = await _active_delivery_with_rider(
        client, fake_redis, sessionmaker, auth_headers, rider_id
    )
    outsider = await _auth(client, OTHER_PHONE)
    res = await client.post(
        f"/api/v1/deliveries/{did}/call", json={"target": "rider"}, headers=outsider
    )
    assert res.status_code == 403, res.text


async def test_call_unavailable_before_trip_is_active(
    client: AsyncClient, auth_headers
) -> None:
    """A pending delivery (no rider yet) can't be called into."""
    created = (
        await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    ).json()
    res = await client.post(
        f"/api/v1/deliveries/{created['id']}/call",
        json={"target": "rider"},
        headers=auth_headers,
    )
    assert res.status_code == 409, res.text


# ----- session reuse + lifecycle --------------------------------------------


async def test_call_session_is_reused_for_the_same_pair(
    client: AsyncClient, auth_headers, fake_redis, sessionmaker
) -> None:
    rider_headers = await _auth(client, RIDER_PHONE)
    rider_id = await _user_id(sessionmaker, RIDER_PHONE)
    did = await _active_delivery_with_rider(
        client, fake_redis, sessionmaker, auth_headers, rider_id
    )
    # Sender opens the bridge, then the rider calls back the same pair.
    first = await client.post(
        f"/api/v1/deliveries/{did}/call", json={"target": "rider"}, headers=auth_headers
    )
    second = await client.post(
        f"/api/v1/deliveries/{did}/call",
        json={"target": "sender"},
        headers=rider_headers,
    )
    assert first.json()["session_id"] == second.json()["session_id"]


async def test_sessions_ended_when_delivery_completes(
    client: AsyncClient, auth_headers, fake_redis, sessionmaker
) -> None:
    rider_headers = await _auth(client, RIDER_PHONE)
    rider_id = await _user_id(sessionmaker, RIDER_PHONE)
    did = await _active_delivery_with_rider(
        client, fake_redis, sessionmaker, auth_headers, rider_id
    )
    await client.post(
        f"/api/v1/deliveries/{did}/call", json={"target": "rider"}, headers=auth_headers
    )
    # Rider drives the delivery to completion (no proof required for this booking).
    for status in ("picked_up", "in_transit", "delivered"):
        res = await client.post(
            f"/api/v1/riders/deliveries/{did}/status",
            json={"status": status},
            headers=rider_headers,
        )
        assert res.status_code == 200, res.text

    row = await _session_row(sessionmaker, did)
    assert row.status == "ended"
    assert row.ended_at is not None


# ----- dispute log + webhook ------------------------------------------------


async def test_call_log_is_visible_to_participants_without_real_numbers(
    client: AsyncClient, auth_headers, fake_redis, sessionmaker
) -> None:
    rider_headers = await _auth(client, RIDER_PHONE)  # noqa: F841
    rider_id = await _user_id(sessionmaker, RIDER_PHONE)
    did = await _active_delivery_with_rider(
        client, fake_redis, sessionmaker, auth_headers, rider_id
    )
    await client.post(
        f"/api/v1/deliveries/{did}/call", json={"target": "rider"}, headers=auth_headers
    )
    log = await client.get(f"/api/v1/deliveries/{did}/calls", headers=auth_headers)
    assert log.status_code == 200, log.text
    body = log.json()
    assert len(body) == 1
    assert {body[0]["party_a_role"], body[0]["party_b_role"]} == {"sender", "rider"}
    # The log exposes masked identifiers only — never the real numbers.
    assert RIDER_PHONE not in log.text and TEST_PHONE not in log.text


async def test_webhook_appends_call_event(
    client: AsyncClient, auth_headers, fake_redis, sessionmaker
) -> None:
    rider_headers = await _auth(client, RIDER_PHONE)  # noqa: F841
    rider_id = await _user_id(sessionmaker, RIDER_PHONE)
    did = await _active_delivery_with_rider(
        client, fake_redis, sessionmaker, auth_headers, rider_id
    )
    await client.post(
        f"/api/v1/deliveries/{did}/call", json={"target": "rider"}, headers=auth_headers
    )
    row = await _session_row(sessionmaker, did)

    hook = await client.post(
        "/api/v1/calls/webhook",
        data={
            "interactionSessionSid": row.provider_session_id,
            "CallStatus": "completed",
            "CallDuration": "42",
        },
    )
    assert hook.status_code == 204, hook.text

    log = await client.get(f"/api/v1/deliveries/{did}/calls", headers=auth_headers)
    events = log.json()[0]["events"]
    assert len(events) == 1
    assert events[0]["status"] == "completed"
    assert events[0]["duration_s"] == 42


async def test_webhook_ignores_unknown_session(client: AsyncClient) -> None:
    res = await client.post(
        "/api/v1/calls/webhook",
        data={"interactionSessionSid": "does-not-exist", "CallStatus": "completed"},
    )
    assert res.status_code == 204, res.text


# ----- SMS fallback ----------------------------------------------------------


async def test_sms_fallback_accepted(
    client: AsyncClient, auth_headers, fake_redis, sessionmaker
) -> None:
    rider_headers = await _auth(client, RIDER_PHONE)
    rider_id = await _user_id(sessionmaker, RIDER_PHONE)
    did = await _active_delivery_with_rider(
        client, fake_redis, sessionmaker, auth_headers, rider_id
    )
    res = await client.post(
        f"/api/v1/deliveries/{did}/call/sms",
        json={"target": "recipient"},
        headers=rider_headers,
    )
    assert res.status_code == 204, res.text
