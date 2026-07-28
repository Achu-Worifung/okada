"""Per-stop verification on multi-drop deliveries (OTP / photo on waypoints)."""
from __future__ import annotations

import io
import uuid

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.deliveries.models import Delivery, DeliveryStop

_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000a49444154789c6360000002000154a24f200000000049454e44ae426082"
)


def _multidrop(method: str) -> dict:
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
        "additional_stops": [
            {
                "dropoff_address": "Cantonments, Accra",
                "dropoff_lat": 5.5800,
                "dropoff_lng": -0.1750,
                "recipient_name": "Kojo",
                "recipient_phone": "+233201112222",
                "package_size": "small",
            }
        ],
    }


async def _advance(client: AsyncClient, headers: dict, did: str, status: str):
    return await client.post(
        f"/api/v1/deliveries/{did}/status", json={"status": status}, headers=headers
    )


async def _to_in_transit(client: AsyncClient, headers: dict, did: str) -> None:
    for status in ("accepted", "picked_up", "in_transit"):
        resp = await _advance(client, headers, did, status)
        assert resp.status_code == 200, resp.text


async def _assign_rider(maker, did: str, rider_id: str) -> None:
    async with maker() as session:
        delivery = await session.get(Delivery, uuid.UUID(did))
        delivery.rider_id = uuid.UUID(rider_id)
        await session.commit()


async def test_otp_stop_requires_its_own_code(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    me = (await client.get("/api/v1/users/me", headers=auth_headers)).json()
    created = (
        await client.post(
            "/api/v1/deliveries", json=_multidrop("otp"), headers=auth_headers
        )
    ).json()
    stop = created["stops"][0]
    assert stop["proof_uploaded"] is False
    assert "verification_code" not in stop  # secret from the sender

    await _to_in_transit(client, auth_headers, created["id"])
    await _assign_rider(sessionmaker, created["id"], me["id"])

    # Wrong/missing code is rejected.
    missing = await client.post(
        f"/api/v1/riders/deliveries/{created['id']}/stops/{stop['id']}/delivered",
        headers=auth_headers,
    )
    assert missing.status_code == 422
    assert missing.json()["error"]["details"]["reason"] == "otp_mismatch"

    # The stop's own code completes it.
    async with sessionmaker() as session:
        code = (
            await session.execute(
                select(DeliveryStop.verification_code).where(
                    DeliveryStop.id == uuid.UUID(stop["id"])
                )
            )
        ).scalar_one()
    ok = await client.post(
        f"/api/v1/riders/deliveries/{created['id']}/stops/{stop['id']}/delivered",
        json={"code": code},
        headers=auth_headers,
    )
    assert ok.status_code == 200, ok.text
    delivered_stop = next(
        s for s in ok.json()["stops"] if s["id"] == stop["id"]
    )
    assert delivered_stop["status"] == "delivered"


async def test_photo_stop_requires_a_proof_photo(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    me = (await client.get("/api/v1/users/me", headers=auth_headers)).json()
    created = (
        await client.post(
            "/api/v1/deliveries", json=_multidrop("photo"), headers=auth_headers
        )
    ).json()
    stop_id = created["stops"][0]["id"]
    did = created["id"]

    await _to_in_transit(client, auth_headers, did)
    await _assign_rider(sessionmaker, did, me["id"])

    blocked = await client.post(
        f"/api/v1/riders/deliveries/{did}/stops/{stop_id}/delivered",
        headers=auth_headers,
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["details"]["reason"] == "proof_required"

    up = await client.post(
        f"/api/v1/riders/deliveries/{did}/stops/{stop_id}/proof",
        files={"file": ("proof.png", io.BytesIO(_PNG), "image/png")},
        headers=auth_headers,
    )
    assert up.status_code == 200, up.text
    assert next(s for s in up.json()["stops"] if s["id"] == stop_id)["proof_uploaded"]

    # Sender can view the stop's proof, and completion now succeeds.
    view = await client.get(
        f"/api/v1/deliveries/{did}/stops/{stop_id}/proof", headers=auth_headers
    )
    assert view.status_code == 200
    assert view.content == _PNG

    done = await client.post(
        f"/api/v1/riders/deliveries/{did}/stops/{stop_id}/delivered",
        headers=auth_headers,
    )
    assert done.status_code == 200


async def test_none_method_leaves_stops_ungated(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    me = (await client.get("/api/v1/users/me", headers=auth_headers)).json()
    created = (
        await client.post(
            "/api/v1/deliveries", json=_multidrop("none"), headers=auth_headers
        )
    ).json()
    stop_id = created["stops"][0]["id"]
    did = created["id"]

    await _to_in_transit(client, auth_headers, did)
    await _assign_rider(sessionmaker, did, me["id"])

    done = await client.post(
        f"/api/v1/riders/deliveries/{did}/stops/{stop_id}/delivered",
        headers=auth_headers,
    )
    assert done.status_code == 200
    assert next(s for s in done.json()["stops"] if s["id"] == stop_id)["status"] == (
        "delivered"
    )
