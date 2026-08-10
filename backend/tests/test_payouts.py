"""Rider withdrawals: balance maths, guards, and transfer-webhook settlement."""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.main import app
from app.modules.enums import (
    DeliveryStatus,
    PaymentMethod,
    PaymentStatus,
    PayoutStatus,
)
from app.modules.payouts.models import Payout

_SECRET = "sk_test_webhook_secret"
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
    "payment_method": "paystack",
}

_METHOD = {
    "provider": "mtn",
    "phone": "+233241111111",
    "account_name": "Kofi Boateng",
}


@pytest.fixture
def _admin_key(monkeypatch: pytest.MonkeyPatch):
    """Admin credentials for the escrow tests that close a dispute."""
    get_settings.cache_clear()
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")
    yield
    get_settings.cache_clear()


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
    *,
    delivered_at: datetime | None = None,
    returns_id: bool = False,
) -> float | tuple[float, uuid.UUID]:
    """Book a delivery, then mark it DELIVERED with the caller as its rider.

    Returns the fare the rider earned from it.

    ``delivered_at`` drives the payout clearing period. Left None the row has no
    completion timestamp, which the balance query reads as already cleared —
    that is how every delivery predating the column behaves, and it is why the
    older tests here still withdraw the moment they deliver.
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
        delivery.delivered_at = delivered_at
        await session.commit()
    fare = float(body["total_fare"])
    return (fare, delivery_id) if returns_id else fare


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


# --- Dispute escrow: clearing, holds, and the deficit ---------------------


async def _set_escrow(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    clearing_hours: int,
    window_hours: int,
) -> None:
    """Retune the escrow knobs the way an operator would from the console.

    The two interact by design: a fare that has cleared is normally past its
    filing window too, so a test that wants to watch a *hold* on its own has to
    take the clearing period out of the picture. Setting ``clearing_hours=0``
    makes every completed fare immediately withdrawable, leaving the dispute as
    the only thing that can hold it back.
    """
    from app.core.config import get_settings as _cfg
    from app.modules.platform.repository import PlatformSettingsRepository

    async with sessionmaker() as session:
        row = await PlatformSettingsRepository(session).get_or_create(_cfg())
        row.payout_clearing_hours = clearing_hours
        row.dispute_window_hours = window_hours
        await session.commit()


async def _settle_with_paystack(
    sessionmaker: async_sessionmaker[AsyncSession], delivery_id: uuid.UUID
) -> None:
    """Turn the booking's cash payment into a settled Paystack one, so an upheld
    dispute has something it can actually refund."""
    from app.modules.deliveries.models import Delivery
    from app.modules.payments.models import Payment

    async with sessionmaker() as session:
        delivery = await session.get(Delivery, delivery_id)
        assert delivery is not None
        delivery.payment_method = PaymentMethod.PAYSTACK
        delivery.payment_status = PaymentStatus.PAID
        payment = (
            await session.execute(
                select(Payment).where(Payment.delivery_id == delivery_id)
            )
        ).scalars().first()
        assert payment is not None, "booking should have written a payment row"
        payment.method = PaymentMethod.PAYSTACK
        payment.status = PaymentStatus.PAID
        payment.provider_ref = f"ps_{delivery_id}"
        await session.commit()


async def _open_dispute(
    client: AsyncClient, headers: dict[str, str], delivery_id: uuid.UUID
) -> str:
    """File a dispute as the sender. In these tests the sender rides their own
    package, so one set of headers is both parties — which is what makes the
    balance effect observable from a single account."""
    res = await client.post(
        "/api/v1/disputes",
        headers=headers,
        json={
            "delivery_id": str(delivery_id),
            "reason": "not_delivered",
            "description": "nothing arrived",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


async def test_fresh_fare_is_earned_but_not_yet_withdrawable(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The clearing period is what makes the hold worth having: without it a
    rider cashes out before the sender has opened the box."""
    fare = await _seed_completed_delivery(
        client, auth_headers, sessionmaker, delivered_at=datetime.now(UTC)
    )

    earnings = (await client.get("/api/v1/riders/earnings", headers=auth_headers)).json()
    assert earnings["total_earned"] == fare  # they earned it
    assert earnings["available_balance"] == 0.0  # but can't take it yet
    assert earnings["pending_clearance"] == fare
    assert earnings["held"] == 0.0

    method_id = await _add_method(client, auth_headers)
    refused = await client.post(
        "/api/v1/riders/payouts",
        json={"amount": fare, "payment_method_id": method_id},
        headers=auth_headers,
    )
    assert refused.status_code == 409, refused.text
    # The rejection names the reason rather than just restating the number.
    assert "clearing" in refused.json()["error"]["message"]


async def test_cleared_fare_becomes_withdrawable(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    fare = await _seed_completed_delivery(
        client,
        auth_headers,
        sessionmaker,
        delivered_at=datetime.now(UTC) - timedelta(hours=48),
    )
    earnings = (await client.get("/api/v1/riders/earnings", headers=auth_headers)).json()
    assert earnings["available_balance"] == fare
    assert earnings["pending_clearance"] == 0.0


async def test_open_dispute_holds_the_fare(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The earnings screen and the withdraw guard have to agree. They are two
    code paths, and used to be two separate implementations of the balance."""
    await _set_escrow(sessionmaker, clearing_hours=0, window_hours=24)
    fare, delivery_id = await _seed_completed_delivery(
        client,
        auth_headers,
        sessionmaker,
        delivered_at=datetime.now(UTC) - timedelta(hours=1),
        returns_id=True,
    )
    await _open_dispute(client, auth_headers, delivery_id)

    earnings = (await client.get("/api/v1/riders/earnings", headers=auth_headers)).json()
    assert earnings["total_earned"] == fare  # still earned
    assert earnings["held"] == fare
    assert earnings["available_balance"] == 0.0

    method_id = await _add_method(client, auth_headers)
    refused = await client.post(
        "/api/v1/riders/payouts",
        json={"amount": fare, "payment_method_id": method_id},
        headers=auth_headers,
    )
    assert refused.status_code == 409, refused.text
    assert "on hold" in refused.json()["error"]["message"]


async def test_dismissing_a_dispute_releases_the_hold(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    _admin_key: None,
) -> None:
    """Releasing writes nothing to the money: a closed dispute simply stops
    matching the hold predicate and the fare rejoins the balance."""
    await _set_escrow(sessionmaker, clearing_hours=0, window_hours=24)
    fare, delivery_id = await _seed_completed_delivery(
        client,
        auth_headers,
        sessionmaker,
        delivered_at=datetime.now(UTC) - timedelta(hours=1),
        returns_id=True,
    )
    dispute_id = await _open_dispute(client, auth_headers, delivery_id)

    closed = await client.post(
        f"/api/v1/admin/disputes/{dispute_id}/resolve",
        headers=_ADMIN,
        json={"status": "dismissed", "note": "Trip record checks out"},
    )
    assert closed.status_code == 200, closed.text

    earnings = (await client.get("/api/v1/riders/earnings", headers=auth_headers)).json()
    assert earnings["held"] == 0.0
    assert earnings["available_balance"] == fare


async def test_upheld_dispute_keeps_the_fare_off_the_balance(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    _admin_key: None,
) -> None:
    """A refunded fare stays held for good — it is the sender's money now, and
    releasing it would pay the same cedi out twice."""
    await _set_escrow(sessionmaker, clearing_hours=0, window_hours=24)
    fare, delivery_id = await _seed_completed_delivery(
        client,
        auth_headers,
        sessionmaker,
        delivered_at=datetime.now(UTC) - timedelta(hours=1),
        returns_id=True,
    )
    await _settle_with_paystack(sessionmaker, delivery_id)
    dispute_id = await _open_dispute(client, auth_headers, delivery_id)

    upheld = await client.post(
        f"/api/v1/admin/disputes/{dispute_id}/resolve",
        headers=_ADMIN,
        json={"status": "resolved", "outcome": "refund_sender"},
    )
    assert upheld.status_code == 200, upheld.text

    earnings = (await client.get("/api/v1/riders/earnings", headers=auth_headers)).json()
    assert earnings["held"] == fare
    assert earnings["available_balance"] == 0.0


async def test_upheld_after_withdrawal_nets_against_future_earnings(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    _admin_key: None,
) -> None:
    """The clawback case. The rider cashed out before the dispute landed, so the
    balance goes notionally negative — it displays as zero, and the deficit eats
    the next fares instead of being written off."""
    await _set_escrow(sessionmaker, clearing_hours=0, window_hours=24)
    cleared = datetime.now(UTC) - timedelta(hours=1)
    fare, delivery_id = await _seed_completed_delivery(
        client, auth_headers, sessionmaker, delivered_at=cleared, returns_id=True
    )
    await _settle_with_paystack(sessionmaker, delivery_id)
    method_id = await _add_method(client, auth_headers)

    # Cash out the whole fare *before* anyone complains.
    paid = await client.post(
        "/api/v1/riders/payouts",
        json={"amount": fare, "payment_method_id": method_id},
        headers=auth_headers,
    )
    assert paid.status_code == 201, paid.text

    dispute_id = await _open_dispute(client, auth_headers, delivery_id)
    upheld = await client.post(
        f"/api/v1/admin/disputes/{dispute_id}/resolve",
        headers=_ADMIN,
        json={"status": "resolved", "outcome": "refund_sender"},
    )
    assert upheld.status_code == 200, upheld.text

    # Notionally -fare, shown as zero rather than as a negative number.
    earnings = (await client.get("/api/v1/riders/earnings", headers=auth_headers)).json()
    assert earnings["available_balance"] == 0.0

    # A second cleared delivery of the same fare only brings them level: the
    # deficit absorbs it rather than the rider being paid for it on top.
    await _seed_completed_delivery(
        client, auth_headers, sessionmaker, delivered_at=cleared
    )
    after = (await client.get("/api/v1/riders/earnings", headers=auth_headers)).json()
    assert after["available_balance"] == 0.0

    # Only a third clears the debt and leaves a fare actually in hand.
    await _seed_completed_delivery(
        client, auth_headers, sessionmaker, delivered_at=cleared
    )
    settled = (await client.get("/api/v1/riders/earnings", headers=auth_headers)).json()
    assert settled["available_balance"] == fare
