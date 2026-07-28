"""Delivery proof of verification: none / OTP / photo, chosen at booking."""
from __future__ import annotations

import io
import uuid

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.deliveries.models import Delivery

_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000a49444154789c6360000002000154a24f200000000049454e44ae426082"
)


def _booking(method: str) -> dict:
    return {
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
        "verification_method": method,
    }


async def _advance(client: AsyncClient, headers: dict, did: str, status: str, **extra):
    return await client.post(
        f"/api/v1/deliveries/{did}/status",
        json={"status": status, **extra},
        headers=headers,
    )


async def _to_in_transit(client: AsyncClient, headers: dict, did: str) -> None:
    for status in ("accepted", "picked_up", "in_transit"):
        resp = await _advance(client, headers, did, status)
        assert resp.status_code == 200, resp.text


async def _code_for(maker: async_sessionmaker[AsyncSession], did: str) -> str:
    async with maker() as session:
        row = await session.execute(
            select(Delivery.verification_code).where(Delivery.id == uuid.UUID(did))
        )
        return row.scalar_one()


async def test_default_method_is_none_and_completes_unguarded(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    created = (
        await client.post(
            "/api/v1/deliveries", json=_booking("none"), headers=auth_headers
        )
    ).json()
    assert created["verification_method"] == "none"
    assert created["proof_uploaded"] is False

    await _to_in_transit(client, auth_headers, created["id"])
    done = await _advance(client, auth_headers, created["id"], "delivered")
    assert done.status_code == 200
    assert done.json()["status"] == "delivered"


async def test_otp_generated_at_booking_but_never_exposed(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    created = (
        await client.post(
            "/api/v1/deliveries", json=_booking("otp"), headers=auth_headers
        )
    ).json()
    assert created["verification_method"] == "otp"
    assert "verification_code" not in created  # secret from the sender

    code = await _code_for(sessionmaker, created["id"])
    assert len(code) == 4 and code.isdigit()


async def test_otp_delivery_requires_the_correct_code(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    did = (
        await client.post(
            "/api/v1/deliveries", json=_booking("otp"), headers=auth_headers
        )
    ).json()["id"]
    await _to_in_transit(client, auth_headers, did)

    # No code / wrong code is rejected.
    missing = await _advance(client, auth_headers, did, "delivered")
    assert missing.status_code == 422
    assert missing.json()["error"]["details"]["reason"] == "otp_mismatch"

    wrong = await _advance(client, auth_headers, did, "delivered", code="0000")
    # The generated code could legitimately be "0000"; guard the assertion.
    code = await _code_for(sessionmaker, did)
    if code != "0000":
        assert wrong.status_code == 422

    # The real code completes it.
    ok = await _advance(client, auth_headers, did, "delivered", code=code)
    assert ok.status_code == 200
    assert ok.json()["status"] == "delivered"


async def test_photo_delivery_requires_a_proof_photo(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    me = (await client.get("/api/v1/users/me", headers=auth_headers)).json()
    did = (
        await client.post(
            "/api/v1/deliveries", json=_booking("photo"), headers=auth_headers
        )
    ).json()["id"]
    await _to_in_transit(client, auth_headers, did)

    # Can't complete without a proof photo.
    blocked = await _advance(client, auth_headers, did, "delivered")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["details"]["reason"] == "proof_required"

    # Assign this user as the rider so the rider-scoped upload is authorised.
    async with sessionmaker() as session:
        delivery = await session.get(Delivery, uuid.UUID(did))
        delivery.rider_id = uuid.UUID(me["id"])
        await session.commit()

    # A non-image upload is rejected...
    bad = await client.post(
        f"/api/v1/riders/deliveries/{did}/proof",
        files={"file": ("x.txt", io.BytesIO(b"nope"), "text/plain")},
        headers=auth_headers,
    )
    assert bad.status_code == 422

    # ...a photo is accepted and flips proof_uploaded.
    up = await client.post(
        f"/api/v1/riders/deliveries/{did}/proof",
        files={"file": ("proof.png", io.BytesIO(_PNG), "image/png")},
        headers=auth_headers,
    )
    assert up.status_code == 200, up.text
    assert up.json()["proof_uploaded"] is True

    # The sender can view it, and completion now succeeds.
    view = await client.get(f"/api/v1/deliveries/{did}/proof", headers=auth_headers)
    assert view.status_code == 200
    assert view.headers["content-type"] == "image/png"
    assert view.content == _PNG

    done = await _advance(client, auth_headers, did, "delivered")
    assert done.status_code == 200
    assert done.json()["status"] == "delivered"
