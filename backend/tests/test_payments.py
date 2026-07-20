"""Tests for the Paystack settlement webhook.

Signature verification and reconciliation are exercised against the HTTP
endpoint with a known secret injected via a settings override.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid

import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.main import app
from app.modules.enums import PaymentStatus
from app.modules.payments.models import Payment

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


@pytest_asyncio.fixture
def with_paystack_secret():
    """Give the webhook a secret to verify against for the duration of a test."""
    app.dependency_overrides[get_settings] = lambda: Settings(paystack_secret_key=_SECRET)
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_settings, None)


def _signed(body: dict) -> tuple[bytes, dict[str, str]]:
    raw = json.dumps(body).encode()
    signature = hmac.new(_SECRET.encode(), raw, hashlib.sha512).hexdigest()
    return raw, {"x-paystack-signature": signature}


async def _create_delivery(client: AsyncClient, headers: dict[str, str]) -> uuid.UUID:
    res = await client.post("/api/v1/deliveries", json=_BOOKING, headers=headers)
    assert res.status_code == 201, res.text
    return uuid.UUID(res.json()["id"])


async def _set_payment_pending(
    sessionmaker: async_sessionmaker[AsyncSession], delivery_id: uuid.UUID
) -> None:
    """Force the booked delivery back to an unsettled state, as it would be with
    a real (non-fake) Paystack that hasn't confirmed yet."""
    from sqlalchemy import select

    from app.modules.deliveries.models import Delivery

    async with sessionmaker() as session:
        delivery = (
            await session.execute(select(Delivery).where(Delivery.id == delivery_id))
        ).scalar_one()
        delivery.payment_status = PaymentStatus.PENDING
        for payment in (
            await session.execute(select(Payment).where(Payment.delivery_id == delivery_id))
        ).scalars():
            payment.status = PaymentStatus.PENDING
            payment.provider_ref = str(delivery_id)
        await session.commit()


async def test_webhook_marks_delivery_paid(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    with_paystack_secret,
) -> None:
    did = await _create_delivery(client, auth_headers)
    await _set_payment_pending(sessionmaker, did)

    raw, sig_headers = _signed(
        {"event": "charge.success", "data": {"reference": str(did), "status": "success"}}
    )
    res = await client.post("/api/v1/webhooks/paystack", content=raw, headers=sig_headers)
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "ok"

    fetched = await client.get(f"/api/v1/deliveries/{did}", headers=auth_headers)
    assert fetched.json()["payment_status"] == "paid"


async def test_webhook_marks_delivery_failed(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    with_paystack_secret,
) -> None:
    did = await _create_delivery(client, auth_headers)
    await _set_payment_pending(sessionmaker, did)

    raw, sig_headers = _signed(
        {"event": "charge.failed", "data": {"reference": str(did), "status": "failed"}}
    )
    res = await client.post("/api/v1/webhooks/paystack", content=raw, headers=sig_headers)
    assert res.status_code == 200, res.text

    fetched = await client.get(f"/api/v1/deliveries/{did}", headers=auth_headers)
    assert fetched.json()["payment_status"] == "failed"


async def test_webhook_rejects_bad_signature(
    client: AsyncClient,
    auth_headers: dict[str, str],
    with_paystack_secret,
) -> None:
    did = await _create_delivery(client, auth_headers)
    body = json.dumps(
        {"event": "charge.success", "data": {"reference": str(did), "status": "success"}}
    ).encode()
    res = await client.post(
        "/api/v1/webhooks/paystack",
        content=body,
        headers={"x-paystack-signature": "deadbeef"},
    )
    assert res.status_code == 401


async def test_webhook_unconfigured_without_secret(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    # No settings override → no secret → the endpoint refuses to act.
    body, sig_headers = _signed(
        {"event": "charge.success", "data": {"reference": str(uuid.uuid4()), "status": "success"}}
    )
    res = await client.post("/api/v1/webhooks/paystack", content=body, headers=sig_headers)
    assert res.status_code == 503
