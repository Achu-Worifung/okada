"""Integration tests for the programmatic Partner API (API keys + webhooks)."""
from __future__ import annotations

import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.api_keys.models import ApiKey
from app.modules.api_keys.security import generate_key, generate_secret, hash_key
from app.modules.enums import MomoProvider, UserRole
from app.modules.payment_methods.models import SavedPaymentMethod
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
    # Deliveries are prepaid; "paystack" is the only bookable method.
    "payment_method": "paystack",
}


async def _mint_key(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    label: str = "Acme Shop",
    phone: str | None = None,
    webhook_url: str | None = None,
    billable: bool = True,
) -> str:
    """Insert a partner service-account + key directly; return the raw key.

    ``billable`` also registers a default MoMo account, which is the normal
    state of a partner who can book at all — pass False to test the account
    that cannot.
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
        if billable:
            session.add(
                SavedPaymentMethod(
                    user_id=partner.id,
                    provider=MomoProvider.MTN,
                    phone="+233241112222",
                    account_name=label,
                    is_default=True,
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


@pytest_asyncio.fixture
async def unbillable_headers(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> dict[str, str]:
    """A partner with a key but no registered account — it cannot book."""
    raw = await _mint_key(sessionmaker, phone="api_unbillable", billable=False)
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


# --------------------------------------------------------------- billing ---
#
# Deliveries are prepaid and a partner has no phone to finish a Paystack checkout
# on, so a booking has to resolve to an account registered up front. These cover
# that it does, and that a booking which can't is refused rather than ridden unpaid.

_MOMO = {
    "provider": "mtn",
    "phone": "+233241112222",
    "account_name": "Acme Shop Ltd",
}


async def test_partner_registers_and_lists_payment_methods(
    client: AsyncClient, unbillable_headers: dict[str, str]
) -> None:
    created = await client.post(
        "/api/v1/partner/payment-methods", json=_MOMO, headers=unbillable_headers
    )
    assert created.status_code == 201, created.text
    body = created.json()
    # The first account registered is the default, whether or not it asked to be.
    assert body["is_default"] is True
    assert body["provider"] == "mtn"

    listed = await client.get(
        "/api/v1/partner/payment-methods", headers=unbillable_headers
    )
    assert listed.status_code == 200
    assert [m["id"] for m in listed.json()] == [body["id"]]

    deleted = await client.delete(
        f"/api/v1/partner/payment-methods/{body['id']}", headers=unbillable_headers
    )
    assert deleted.status_code == 204
    emptied = await client.get(
        "/api/v1/partner/payment-methods", headers=unbillable_headers
    )
    assert emptied.json() == []


async def test_booking_debits_the_registered_account(
    client: AsyncClient, unbillable_headers: dict[str, str], monkeypatch
) -> None:
    """A booking that names no account falls back to the registered default —
    and reaches the direct-debit call, not the hosted checkout nobody can finish."""
    from app.providers.payments_paystack.fake import FakePaystackProvider

    charged: list[dict] = []
    original = FakePaystackProvider.charge_momo

    async def spy(self, **kwargs):
        charged.append(kwargs)
        return await original(self, **kwargs)

    monkeypatch.setattr(FakePaystackProvider, "charge_momo", spy)

    method = (
        await client.post(
            "/api/v1/partner/payment-methods", json=_MOMO, headers=unbillable_headers
        )
    ).json()

    created = await client.post(
        "/api/v1/partner/deliveries", json=_BOOKING, headers=unbillable_headers
    )
    assert created.status_code == 201, created.text
    assert created.json()["payment_status"] == "paid"
    assert [c["phone"] for c in charged] == [_MOMO["phone"]]
    assert method["is_default"] is True


async def test_booking_without_an_account_is_refused(
    client: AsyncClient, unbillable_headers: dict[str, str]
) -> None:
    response = await client.post(
        "/api/v1/partner/deliveries", json=_BOOKING, headers=unbillable_headers
    )
    assert response.status_code == 400, response.text
    assert "payment-methods" in response.json()["error"]["message"]

    # Nothing was booked: a refused payment must not leave a rider on the hook.
    listed = await client.get("/api/v1/partner/deliveries", headers=unbillable_headers)
    assert listed.json() == []


async def test_cash_booking_is_refused(
    client: AsyncClient, partner_headers: dict[str, str]
) -> None:
    """Riders collect nothing at the door, so a cash booking would be a
    delivery ridden and never paid for. Refused even with billing set up."""
    response = await client.post(
        "/api/v1/partner/deliveries",
        json={**_BOOKING, "payment_method": "cash"},
        headers=partner_headers,
    )
    assert response.status_code == 400, response.text
    assert "prepaid" in response.json()["error"]["message"]

    listed = await client.get("/api/v1/partner/deliveries", headers=partner_headers)
    assert listed.json() == []


async def test_partners_cannot_bill_each_others_accounts(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    key_a = await _mint_key(
        sessionmaker, label="A", phone="api_bill_a", billable=False
    )
    key_b = await _mint_key(
        sessionmaker, label="B", phone="api_bill_b", billable=False
    )
    headers_a = {"Authorization": f"Bearer {key_a}"}
    headers_b = {"Authorization": f"Bearer {key_b}"}

    method_a = (
        await client.post(
            "/api/v1/partner/payment-methods", json=_MOMO, headers=headers_a
        )
    ).json()

    # B naming A's account gets the same answer as naming one that doesn't exist.
    response = await client.post(
        "/api/v1/partner/deliveries",
        json={**_BOOKING, "payment_method_id": method_a["id"]},
        headers=headers_b,
    )
    assert response.status_code == 404, response.text
    listed_b = await client.get(
        "/api/v1/partner/payment-methods", headers=headers_b
    )
    assert listed_b.json() == []


async def test_unresolvable_momo_account_is_refused(
    client: AsyncClient, unbillable_headers: dict[str, str], monkeypatch
) -> None:
    """A number the network doesn't know is caught here, not at the first booking."""
    from app.providers.payments_paystack.fake import FakePaystackProvider

    async def unknown(self, *, phone: str, provider: str):
        return None

    monkeypatch.setattr(FakePaystackProvider, "resolve_momo_account", unknown)

    response = await client.post(
        "/api/v1/partner/payment-methods",
        json={**_MOMO, "phone": "+233240000000"},
        headers=unbillable_headers,
    )
    assert response.status_code == 400, response.text
    assert "MTN" in response.json()["error"]["message"]

    listed = await client.get(
        "/api/v1/partner/payment-methods", headers=unbillable_headers
    )
    assert listed.json() == []


async def test_verification_stores_the_name_the_network_holds(
    client: AsyncClient, unbillable_headers: dict[str, str], monkeypatch
) -> None:
    """Paystack's copy of the holder wins — a mismatched name gets debits declined."""
    from app.providers.payments_paystack.base import ResolvedMomoAccount
    from app.providers.payments_paystack.fake import FakePaystackProvider

    async def resolves(self, *, phone: str, provider: str):
        return ResolvedMomoAccount(account_name="ACME SHOP LIMITED")

    monkeypatch.setattr(FakePaystackProvider, "resolve_momo_account", resolves)

    created = await client.post(
        "/api/v1/partner/payment-methods",
        json={**_MOMO, "account_name": "acme shop"},
        headers=unbillable_headers,
    )
    assert created.status_code == 201, created.text
    assert created.json()["account_name"] == "ACME SHOP LIMITED"


async def test_paystack_being_down_does_not_block_registration(
    client: AsyncClient, unbillable_headers: dict[str, str], monkeypatch
) -> None:
    """Not reaching Paystack is not an answer. Refusing on it would mean a
    provider outage locks every partner out of setting billing up at all."""
    from app.core.exceptions import ProviderError
    from app.providers.payments_paystack.fake import FakePaystackProvider

    async def unreachable(self, *, phone: str, provider: str):
        raise ProviderError("Paystack request failed.")

    monkeypatch.setattr(FakePaystackProvider, "resolve_momo_account", unreachable)

    created = await client.post(
        "/api/v1/partner/payment-methods", json=_MOMO, headers=unbillable_headers
    )
    assert created.status_code == 201, created.text
    # Saved unverified, with the name we were given rather than one we invented.
    assert created.json()["account_name"] == _MOMO["account_name"]
