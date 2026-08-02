"""Integration tests for the programmatic Partner API (API keys + webhooks)."""
from __future__ import annotations

import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.api_keys.models import ApiKey
from app.modules.api_keys.security import generate_key, generate_secret, hash_key
from app.modules.enums import UserRole
from app.modules.users.models import User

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


async def _mint_key(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    label: str = "Acme Shop",
    phone: str | None = None,
    webhook_url: str | None = None,
) -> str:
    """Insert a partner service-account + key directly; return the raw key."""
    raw, prefix = generate_key()
    async with sessionmaker() as session:
        partner = User(
            phone=phone or f"api_{prefix}",
            name=label,
            role=UserRole.SENDER,
        )
        session.add(partner)
        await session.flush()
        session.add(
            ApiKey(
                user_id=partner.id,
                label=label,
                key_prefix=prefix,
                key_hash=hash_key(raw),
                webhook_url=webhook_url,
                webhook_secret=generate_secret() if webhook_url else None,
            )
        )
        await session.commit()
    return raw


@pytest_asyncio.fixture
async def partner_headers(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> dict[str, str]:
    raw = await _mint_key(sessionmaker)
    return {"Authorization": f"Bearer {raw}"}


async def test_partner_quote(client: AsyncClient, partner_headers: dict[str, str]) -> None:
    response = await client.post(
        "/api/v1/partner/quotes",
        json={
            "pickup_lat": 5.5560,
            "pickup_lng": -0.1820,
            "dropoff_lat": 5.6360,
            "dropoff_lng": -0.1530,
        },
        headers=partner_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["total_fare"] > 0


async def test_partner_books_and_reads_delivery(
    client: AsyncClient, partner_headers: dict[str, str]
) -> None:
    created = await client.post(
        "/api/v1/partner/deliveries", json=_BOOKING, headers=partner_headers
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "pending"
    assert body["distance_km"] > 0
    assert body["total_fare"] > 0
    delivery_id = body["id"]

    listed = await client.get("/api/v1/partner/deliveries", headers=partner_headers)
    assert listed.status_code == 200
    assert [d["id"] for d in listed.json()] == [delivery_id]

    fetched = await client.get(
        f"/api/v1/partner/deliveries/{delivery_id}", headers=partner_headers
    )
    assert fetched.status_code == 200
    assert fetched.json()["id"] == delivery_id


async def test_partner_cancel(
    client: AsyncClient, partner_headers: dict[str, str]
) -> None:
    created = await client.post(
        "/api/v1/partner/deliveries", json=_BOOKING, headers=partner_headers
    )
    delivery_id = created.json()["id"]
    cancelled = await client.post(
        f"/api/v1/partner/deliveries/{delivery_id}/cancel", headers=partner_headers
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"


async def test_missing_key_is_unauthorized(client: AsyncClient) -> None:
    response = await client.post("/api/v1/partner/deliveries", json=_BOOKING)
    assert response.status_code == 401


async def test_invalid_key_is_unauthorized(client: AsyncClient) -> None:
    response = await client.get(
        "/api/v1/partner/deliveries",
        headers={"Authorization": "Bearer sk_live_not-a-real-key"},
    )
    assert response.status_code == 401


async def test_revoked_key_is_unauthorized(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    from datetime import UTC, datetime

    from sqlalchemy import select

    raw = await _mint_key(sessionmaker, label="Revoked", phone="api_revoked")
    async with sessionmaker() as session:
        key = (await session.execute(select(ApiKey))).scalars().first()
        key.revoked_at = datetime.now(UTC)
        await session.commit()

    response = await client.get(
        "/api/v1/partner/deliveries", headers={"Authorization": f"Bearer {raw}"}
    )
    assert response.status_code == 401


async def test_partners_are_isolated(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    key_a = await _mint_key(sessionmaker, label="A", phone="api_aaa")
    key_b = await _mint_key(sessionmaker, label="B", phone="api_bbb")
    headers_a = {"Authorization": f"Bearer {key_a}"}
    headers_b = {"Authorization": f"Bearer {key_b}"}

    created = await client.post(
        "/api/v1/partner/deliveries", json=_BOOKING, headers=headers_a
    )
    delivery_id = created.json()["id"]

    # Partner B cannot see partner A's delivery.
    forbidden = await client.get(
        f"/api/v1/partner/deliveries/{delivery_id}", headers=headers_b
    )
    assert forbidden.status_code == 403
    listed_b = await client.get("/api/v1/partner/deliveries", headers=headers_b)
    assert listed_b.json() == []


async def test_set_and_read_webhook(
    client: AsyncClient, partner_headers: dict[str, str]
) -> None:
    put = await client.put(
        "/api/v1/partner/webhook",
        json={"webhook_url": "https://example.com/hooks/okadadrop"},
        headers=partner_headers,
    )
    assert put.status_code == 200, put.text
    body = put.json()
    assert body["webhook_url"] == "https://example.com/hooks/okadadrop"
    assert body["webhook_secret"]  # returned once on set

    got = await client.get("/api/v1/partner/webhook", headers=partner_headers)
    assert got.status_code == 200
    assert got.json()["webhook_url"] == "https://example.com/hooks/okadadrop"
    assert got.json()["webhook_secret"] is None  # never read back
