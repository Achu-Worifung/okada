"""Integration tests for the programmatic Fleet API (API keys + webhooks).

The billing half of this file used to assert the opposite of what it asserts
now. A "partner" was a shipper that prepaid us through our own Paystack account
before a rider would move; a partner is now a fleet that dispatches its own
riders and settles with its own customers. The tests at the bottom pin that
inversion down, because it is the whole point of the pivot and the thing most
likely to be undone by accident.
"""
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
    # The rider collects at the door and the fleet settles with its customer;
    # we record the amount and touch none of it. "cash" is the only bookable
    # method — see ``_resolve_billing`` in the partner router.
    "payment_method": "cash",
}


async def _mint_key(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    label: str = "Acme Shop",
    phone: str | None = None,
    webhook_url: str | None = None,
) -> str:
    """Insert a fleet service-account + key directly; return the raw key.

    There is nothing to register alongside it any more: a key with no payment
    method behind it is the normal — and only — state of a fleet.
    """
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



# -- staying out of the money path ----------------------------------------
#
# These are the pivot's load-bearing assertions. Before it, this API refused
# cash and demanded a Mobile Money account it could debit in *our* Paystack
# balance — which is what made us the courier rather than the courier's
# software, and what put us inside Ghana's Payment Systems and Services Act
# 2019 (Act 987). If any of these start failing, that exposure is back.


async def test_a_cash_booking_is_the_normal_case(
    client: AsyncClient, partner_headers: dict[str, str]
) -> None:
    """A fleet books against its own riders and nobody charges anybody here."""
    response = await client.post(
        "/api/v1/partner/deliveries", json=_BOOKING, headers=partner_headers
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "pending"
    # The fare is still computed — the fleet needs the number for its own books
    # — but nothing has been collected, so it cannot read as paid.
    assert body["total_fare"] > 0
    assert body["payment_status"] != "paid"


async def test_asking_us_to_take_a_card_is_refused_loudly(
    client: AsyncClient, partner_headers: dict[str, str]
) -> None:
    """Refused, not silently downgraded to cash.

    A caller sending ``paystack`` is working from the old contract. Booking it
    as cash anyway would leave them believing a fare had been collected when
    none had, and they would discover it at reconciliation rather than at the
    call.
    """
    response = await client.post(
        "/api/v1/partner/deliveries",
        json={**_BOOKING, "payment_method": "paystack"},
        headers=partner_headers,
    )
    assert response.status_code == 400, response.text
    assert "no longer collects fares" in response.json()["error"]["message"]


async def test_there_is_no_payment_method_surface_left(
    client: AsyncClient, partner_headers: dict[str, str]
) -> None:
    """The routes are gone, not merely guarded.

    An endpoint that does not exist cannot be reached by a mistake in an auth
    check, which is why registration was removed rather than gated.
    """
    for method, path in (
        ("GET", "/api/v1/partner/payment-methods"),
        ("POST", "/api/v1/partner/payment-methods"),
        ("GET", "/api/v1/developer/payment-methods"),
    ):
        response = await client.request(method, path, headers=partner_headers, json={})
        assert response.status_code == 404, f"{method} {path} -> {response.status_code}"


async def test_booking_writes_no_payment_row(
    client: AsyncClient,
    partner_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The strongest form of the claim: no money record is created at all.

    A cash amount is a bookkeeping fact for the fleet, carried on the delivery
    itself. It does not need a ``payments`` row, and writing one would be the
    first step back towards treating a fare as ours.
    """
    from sqlalchemy import func, select

    from app.modules.payments.models import Payment

    booked = await client.post(
        "/api/v1/partner/deliveries", json=_BOOKING, headers=partner_headers
    )
    assert booked.status_code == 201, booked.text

    async with sessionmaker() as session:
        charged = await session.scalar(
            select(func.count())
            .select_from(Payment)
            .where(Payment.provider_ref.is_not(None))
        )
    assert charged == 0
