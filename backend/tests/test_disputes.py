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
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.modules.deliveries.models import Delivery
from app.modules.enums import DeliveryStatus, PaymentMethod, PaymentStatus
from app.modules.payments.models import Payment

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
    delivered_at: datetime | None = None,
) -> None:
    """Pin a rider onto a delivery and set its status (skips the dispatch flow).

    ``delivered_at`` is what the filing window measures from. Left None the
    delivery has no completion timestamp, which the service treats as having no
    deadline — the same as every row that predates the column."""
    async with sessionmaker() as session:
        delivery = await session.get(Delivery, delivery_id)
        assert delivery is not None
        delivery.rider_id = rider_id
        delivery.status = status
        delivery.delivered_at = delivered_at
        await session.commit()


async def _pay_with_paystack(
    sessionmaker: async_sessionmaker[AsyncSession],
    delivery_id: uuid.UUID,
    *,
    reference: str = "ps_ref_123",
) -> None:
    """Mark a delivery settled through Paystack, with the Payment row a refund
    needs to find. Bookings here default to cash, which is deliberately *not*
    refundable — this is what an online order looks like.

    Booking already writes a Payment row, so this settles that one rather than
    adding a second: a delivery with two payment records is not a state the app
    produces, and testing against it would prove nothing.
    """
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
        if payment is None:
            payment = Payment(delivery_id=delivery_id, amount=delivery.total_fare)
            session.add(payment)
        payment.method = PaymentMethod.PAYSTACK
        payment.status = PaymentStatus.PAID
        payment.provider_ref = reference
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

    # Dismissing decided the money too: no fault found means the fare was always
    # the rider's, so the hold lapses without the operator restating it.
    assert resolved.json()["outcome"] == "release_to_rider"

    # A resolved dispute can't be resolved again.
    again = await client.post(
        f"/api/v1/admin/disputes/{dispute_id}/resolve",
        headers=_ADMIN,
        json={"status": "resolved", "outcome": "release_to_rider"},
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

    # Banned for how they rode, but the package still arrived — so the fare is
    # theirs. Exactly the case that makes outcome a separate axis from status:
    # "this complaint is valid" and "the sender gets their money back" are not
    # the same decision, and RESOLVED alone cannot tell them apart.
    resolved = await client.post(
        f"/api/v1/admin/disputes/{dispute_id}/resolve",
        headers=_ADMIN,
        json={
            "status": "resolved",
            "outcome": "release_to_rider",
            "note": "Confirmed",
            "ban_rider": True,
        },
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


# --- Escrow: the filing window and where the fare goes --------------------


async def test_dispute_after_the_window_is_rejected(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A complaint filed past the deadline can't freeze a fare the rider has
    long since been paid. The window is what bounds the platform's exposure."""
    _rider_headers, rider_id = await _make_rider(client, "+233201115577")
    delivery_id = await _book(client, auth_headers)
    # Default window is 24h; this one finished two days ago.
    await _assign_rider(
        sessionmaker,
        delivery_id,
        rider_id,
        delivered_at=datetime.now(UTC) - timedelta(days=2),
    )

    late = await client.post(
        "/api/v1/disputes",
        headers=auth_headers,
        json={
            "delivery_id": str(delivery_id),
            "reason": "damaged",
            "description": "the box was crushed",
        },
    )
    assert late.status_code == 409, late.text
    assert "24 hours" in late.json()["error"]["message"]


async def test_dispute_inside_the_window_is_accepted(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    _rider_headers, rider_id = await _make_rider(client, "+233201115588")
    delivery_id = await _book(client, auth_headers)
    await _assign_rider(
        sessionmaker,
        delivery_id,
        rider_id,
        delivered_at=datetime.now(UTC) - timedelta(hours=1),
    )

    opened = await client.post(
        "/api/v1/disputes",
        headers=auth_headers,
        json={
            "delivery_id": str(delivery_id),
            "reason": "damaged",
            "description": "the box was crushed",
        },
    )
    assert opened.status_code == 201, opened.text
    assert opened.json()["outcome"] is None


async def test_cannot_dispute_a_delivery_still_in_flight(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Filing freezes the fare, so there has to be a completed job to freeze."""
    _rider_headers, rider_id = await _make_rider(client, "+233201115599")
    delivery_id = await _book(client, auth_headers)
    await _assign_rider(
        sessionmaker, delivery_id, rider_id, status=DeliveryStatus.IN_TRANSIT
    )

    early = await client.post(
        "/api/v1/disputes",
        headers=auth_headers,
        json={
            "delivery_id": str(delivery_id),
            "reason": "late",
            "description": "still not here",
        },
    )
    assert early.status_code == 409, early.text


async def test_resolving_refund_sender_refunds_the_payment(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    _admin_key: None,
) -> None:
    """An upheld dispute returns the money and says so in the payment record.

    Previously a reversal was only visible in the Paystack dashboard; the row
    here stayed PAID, so the database claimed money we no longer held."""
    _rider_headers, rider_id = await _make_rider(client, "+233201116611")
    delivery_id = await _book(client, auth_headers)
    await _assign_rider(sessionmaker, delivery_id, rider_id)
    await _pay_with_paystack(sessionmaker, delivery_id)

    opened = await client.post(
        "/api/v1/disputes",
        headers=auth_headers,
        json={
            "delivery_id": str(delivery_id),
            "reason": "not_delivered",
            "description": "marked delivered but nothing arrived",
        },
    )
    dispute_id = opened.json()["id"]

    resolved = await client.post(
        f"/api/v1/admin/disputes/{dispute_id}/resolve",
        headers=_ADMIN,
        json={
            "status": "resolved",
            "outcome": "refund_sender",
            "note": "Trip record shows no drop-off",
        },
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["outcome"] == "refund_sender"

    async with sessionmaker() as session:
        delivery = await session.get(Delivery, delivery_id)
        assert delivery is not None
        assert delivery.payment_status is PaymentStatus.REFUNDED
        payments = (
            await session.execute(
                select(Payment).where(Payment.delivery_id == delivery_id)
            )
        ).scalars().all()
        assert [p.status for p in payments] == [PaymentStatus.REFUNDED]


async def test_cash_delivery_cannot_be_refunded(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    _admin_key: None,
) -> None:
    """There is nothing to send back through Paystack, so the operator is told
    to settle it directly rather than the case closing on a refund that never
    happened."""
    _rider_headers, rider_id = await _make_rider(client, "+233201116622")
    delivery_id = await _book(client, auth_headers)  # _BOOKING pays cash
    await _assign_rider(sessionmaker, delivery_id, rider_id)

    opened = await client.post(
        "/api/v1/disputes",
        headers=auth_headers,
        json={
            "delivery_id": str(delivery_id),
            "reason": "lost",
            "description": "never turned up",
        },
    )
    dispute_id = opened.json()["id"]

    refused = await client.post(
        f"/api/v1/admin/disputes/{dispute_id}/resolve",
        headers=_ADMIN,
        json={"status": "resolved", "outcome": "refund_sender"},
    )
    assert refused.status_code == 409, refused.text
    assert "cash" in refused.json()["error"]["message"].lower()

    # And the case is still open, so the fare stays held rather than being
    # released by a resolution that failed halfway.
    still = await client.get(f"/api/v1/admin/disputes/{dispute_id}", headers=_ADMIN)
    assert still.json()["status"] == "open"


async def test_resolving_requires_an_explicit_outcome(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    _admin_key: None,
) -> None:
    """RESOLVED covers banning a rider and refunding a sender alike, so the
    money decision has to be stated rather than inferred from the status."""
    _rider_headers, rider_id = await _make_rider(client, "+233201116633")
    delivery_id = await _book(client, auth_headers)
    await _assign_rider(sessionmaker, delivery_id, rider_id)
    opened = await client.post(
        "/api/v1/disputes",
        headers=auth_headers,
        json={
            "delivery_id": str(delivery_id),
            "reason": "rude_behaviour",
            "description": "shouted at my recipient",
        },
    )
    dispute_id = opened.json()["id"]

    vague = await client.post(
        f"/api/v1/admin/disputes/{dispute_id}/resolve",
        headers=_ADMIN,
        json={"status": "resolved", "note": "spoke to them"},
    )
    assert vague.status_code == 422, vague.text

    # Advancing to under_review carries no outcome — nothing is decided yet.
    triaged = await client.post(
        f"/api/v1/admin/disputes/{dispute_id}/resolve",
        headers=_ADMIN,
        json={"status": "under_review", "outcome": "release_to_rider"},
    )
    assert triaged.status_code == 422, triaged.text


async def test_sender_delivery_read_carries_the_reporting_deadline(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The app hides the report flow past this deadline, so it has to be on the
    delivery and it has to agree with what ``open`` enforces."""
    _rider_headers, rider_id = await _make_rider(client, "+233201117711")
    delivery_id = await _book(client, auth_headers)
    delivered = datetime.now(UTC) - timedelta(hours=1)
    await _assign_rider(sessionmaker, delivery_id, rider_id, delivered_at=delivered)

    body = (
        await client.get(f"/api/v1/deliveries/{delivery_id}", headers=auth_headers)
    ).json()
    assert body["delivered_at"] is not None
    deadline = datetime.fromisoformat(body["disputable_until"])
    # Default window is 24h from drop-off.
    assert abs((deadline - (delivered + timedelta(hours=24))).total_seconds()) < 2

    # And it agrees with the guard: still inside, so filing works.
    opened = await client.post(
        "/api/v1/disputes",
        headers=auth_headers,
        json={
            "delivery_id": str(delivery_id),
            "reason": "damaged",
            "description": "crushed corner",
        },
    )
    assert opened.status_code == 201, opened.text


async def test_undelivered_and_expired_deliveries_carry_no_deadline(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """No deadline on something that hasn't completed — there is nothing to
    report yet, and a date would be a promise about a job still in progress."""
    _rider_headers, rider_id = await _make_rider(client, "+233201117722")
    delivery_id = await _book(client, auth_headers)
    await _assign_rider(
        sessionmaker, delivery_id, rider_id, status=DeliveryStatus.IN_TRANSIT
    )
    body = (
        await client.get(f"/api/v1/deliveries/{delivery_id}", headers=auth_headers)
    ).json()
    assert body["disputable_until"] is None

    # A delivered row that predates delivered_at has nothing to measure from,
    # so it stays reportable rather than silently expiring.
    await _assign_rider(sessionmaker, delivery_id, rider_id, delivered_at=None)
    legacy = (
        await client.get(f"/api/v1/deliveries/{delivery_id}", headers=auth_headers)
    ).json()
    assert legacy["disputable_until"] is None
