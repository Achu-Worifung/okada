"""Rider withdrawals: balance maths, guards, and transfer-webhook settlement."""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid

import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.main import app
from app.modules.enums import DeliveryStatus, PayoutStatus
from app.modules.payouts.models import Payout

_SECRET = "sk_test_webhook_secret"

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
    "payment_method": "paystack",
}

_METHOD = {
    "provider": "mtn",
    "phone": "+233241111111",
    "account_name": "Kofi Boateng",
}


@pytest_asyncio.fixture
def with_paystack_secret():
    app.dependency_overrides[get_settings] = lambda: Settings(paystack_secret_key=_SECRET)
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_settings, None)


def _signed(body: dict) -> tuple[bytes, dict[str, str]]:
    raw = json.dumps(body).encode()
    signature = hmac.new(_SECRET.encode(), raw, hashlib.sha512).hexdigest()
    return raw, {"x-paystack-signature": signature}


async def _seed_completed_delivery(
    client: AsyncClient,
    headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> float:
    """Book a delivery, then mark it DELIVERED with the caller as its rider.

    Returns the fare the rider earned from it.
    """
    from app.modules.deliveries.models import Delivery

    res = await client.post("/api/v1/deliveries", json=_BOOKING, headers=headers)
    assert res.status_code == 201, res.text
    body = res.json()
    delivery_id = uuid.UUID(body["id"])
    rider_id = uuid.UUID(body["sender_id"])  # same user rides their own package

    async with sessionmaker() as session:
        delivery = (
            await session.execute(select(Delivery).where(Delivery.id == delivery_id))
        ).scalar_one()
        delivery.rider_id = rider_id
        delivery.status = DeliveryStatus.DELIVERED
        await session.commit()
    return float(body["total_fare"])


async def _add_method(client: AsyncClient, headers: dict[str, str]) -> str:
    res = await client.post("/api/v1/payment-methods", json=_METHOD, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


async def test_earnings_include_available_balance(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    fare = await _seed_completed_delivery(client, auth_headers, sessionmaker)

    earnings = (await client.get("/api/v1/riders/earnings", headers=auth_headers)).json()
    assert earnings["completed_deliveries"] == 1
    assert earnings["total_earned"] == fare
    assert earnings["total_withdrawn"] == 0.0
    assert earnings["available_balance"] == fare


async def test_withdraw_happy_path(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    fare = await _seed_completed_delivery(client, auth_headers, sessionmaker)
    method_id = await _add_method(client, auth_headers)

    amount = round(fare / 2, 2)
    res = await client.post(
        "/api/v1/riders/payouts",
        json={"amount": amount, "payment_method_id": method_id},
        headers=auth_headers,
    )
    assert res.status_code == 201, res.text
    payout = res.json()
    # The fake transfers provider settles instantly.
    assert payout["status"] == "success"
    assert payout["amount"] == amount

    earnings = (await client.get("/api/v1/riders/earnings", headers=auth_headers)).json()
    assert earnings["total_withdrawn"] == amount
    assert earnings["available_balance"] == round(fare - amount, 2)

    history = (await client.get("/api/v1/riders/payouts", headers=auth_headers)).json()
    assert [p["id"] for p in history] == [payout["id"]]


async def test_withdraw_over_balance_rejected(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    fare = await _seed_completed_delivery(client, auth_headers, sessionmaker)
    method_id = await _add_method(client, auth_headers)

    res = await client.post(
        "/api/v1/riders/payouts",
        json={"amount": fare + 1, "payment_method_id": method_id},
        headers=auth_headers,
    )
    assert res.status_code == 409


async def test_withdraw_requires_positive_amount(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    method_id = await _add_method(client, auth_headers)
    res = await client.post(
        "/api/v1/riders/payouts",
        json={"amount": 0, "payment_method_id": method_id},
        headers=auth_headers,
    )
    assert res.status_code == 422


async def test_withdraw_with_foreign_method_404s(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    await _seed_completed_delivery(client, auth_headers, sessionmaker)
    res = await client.post(
        "/api/v1/riders/payouts",
        json={"amount": 1.0, "payment_method_id": str(uuid.uuid4())},
        headers=auth_headers,
    )
    assert res.status_code == 404


async def test_second_withdrawal_blocked_while_pending(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    fare = await _seed_completed_delivery(client, auth_headers, sessionmaker)
    method_id = await _add_method(client, auth_headers)

    first = (
        await client.post(
            "/api/v1/riders/payouts",
            json={"amount": 1.0, "payment_method_id": method_id},
            headers=auth_headers,
        )
    ).json()
    # Simulate a live transfer still in flight.
    async with sessionmaker() as session:
        payout = (
            await session.execute(
                select(Payout).where(Payout.id == uuid.UUID(first["id"]))
            )
        ).scalar_one()
        payout.status = PayoutStatus.PENDING
        await session.commit()

    res = await client.post(
        "/api/v1/riders/payouts",
        json={"amount": 1.0, "payment_method_id": method_id},
        headers=auth_headers,
    )
    assert res.status_code == 409
    assert fare > 2  # the block was the pending payout, not the balance


async def _force_pending_with_ref(
    sessionmaker: async_sessionmaker[AsyncSession], payout_id: str
) -> None:
    async with sessionmaker() as session:
        payout = (
            await session.execute(
                select(Payout).where(Payout.id == uuid.UUID(payout_id))
            )
        ).scalar_one()
        payout.status = PayoutStatus.PENDING
        payout.provider_ref = payout_id
        await session.commit()


async def test_transfer_webhook_settles_payout(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    with_paystack_secret,
) -> None:
    await _seed_completed_delivery(client, auth_headers, sessionmaker)
    method_id = await _add_method(client, auth_headers)
    payout = (
        await client.post(
            "/api/v1/riders/payouts",
            json={"amount": 1.0, "payment_method_id": method_id},
            headers=auth_headers,
        )
    ).json()
    await _force_pending_with_ref(sessionmaker, payout["id"])

    raw, sig = _signed(
        {"event": "transfer.success", "data": {"reference": payout["id"], "status": "success"}}
    )
    res = await client.post("/api/v1/webhooks/paystack", content=raw, headers=sig)
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    history = (await client.get("/api/v1/riders/payouts", headers=auth_headers)).json()
    assert history[0]["status"] == "success"


async def test_transfer_webhook_failure_returns_money(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    with_paystack_secret,
) -> None:
    fare = await _seed_completed_delivery(client, auth_headers, sessionmaker)
    method_id = await _add_method(client, auth_headers)
    payout = (
        await client.post(
            "/api/v1/riders/payouts",
            json={"amount": 2.0, "payment_method_id": method_id},
            headers=auth_headers,
        )
    ).json()
    await _force_pending_with_ref(sessionmaker, payout["id"])

    raw, sig = _signed(
        {"event": "transfer.failed", "data": {"reference": payout["id"], "status": "failed"}}
    )
    res = await client.post("/api/v1/webhooks/paystack", content=raw, headers=sig)
    assert res.status_code == 200

    history = (await client.get("/api/v1/riders/payouts", headers=auth_headers)).json()
    assert history[0]["status"] == "failed"
    # A failed payout releases its amount back to the balance.
    earnings = (await client.get("/api/v1/riders/earnings", headers=auth_headers)).json()
    assert earnings["available_balance"] == fare


async def test_transfer_webhook_unknown_reference_ignored(
    client: AsyncClient, with_paystack_secret
) -> None:
    raw, sig = _signed(
        {"event": "transfer.success", "data": {"reference": str(uuid.uuid4()), "status": "success"}}
    )
    res = await client.post("/api/v1/webhooks/paystack", content=raw, headers=sig)
    assert res.status_code == 200
    assert res.json()["status"] == "ignored"


async def test_booking_with_saved_momo_method(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    method_id = await _add_method(client, auth_headers)
    res = await client.post(
        "/api/v1/deliveries",
        json={**_BOOKING, "payment_method_id": method_id},
        headers=auth_headers,
    )
    assert res.status_code == 201, res.text
    # Fake charge_momo settles instantly.
    assert res.json()["payment_status"] == "paid"


async def test_booking_with_foreign_momo_method_404s(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    res = await client.post(
        "/api/v1/deliveries",
        json={**_BOOKING, "payment_method_id": str(uuid.uuid4())},
        headers=auth_headers,
    )
    assert res.status_code == 404
