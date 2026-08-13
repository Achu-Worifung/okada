"""New-order alerts to the seller, and order-status notifications to the customer."""
from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.providers.email.base import EmailMessage
from tests.test_orders import _order_payload, _seller_with_catalog, _store_id


class _RecordingEmail:
    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []

    async def send(self, message: EmailMessage) -> None:
        self.sent.append(message)


class _RecordingSms:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    async def send(self, phone, message) -> None:
        self.sent.append((phone, message))


async def test_placing_an_order_emails_and_texts_the_seller(
    client: AsyncClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    email, sms = _RecordingEmail(), _RecordingSms()
    monkeypatch.setattr(
        "app.modules.orders.router.build_email_sender", lambda _s: email
    )
    monkeypatch.setattr("app.modules.orders.router.build_sms_sender", lambda _s: sms)

    seller, item_id = await _seller_with_catalog(client)
    # Give the seller a phone so the SMS path fires too.
    await client.put("/api/v1/seller/me", json={"phone": "+233201112222"}, headers=seller)
    store_id = await _store_id(client, auth_headers)

    placed = await client.post(
        "/api/v1/orders", json=_order_payload(store_id, item_id), headers=auth_headers
    )
    assert placed.status_code == 201, placed.text

    assert len(email.sent) == 1
    assert email.sent[0].to == "ama@shop.gh"
    assert "new order" in email.sent[0].text.lower()
    assert len(sms.sent) == 1
    assert sms.sent[0][0] == "+233201112222"


async def test_seller_advance_notifies_the_customer_inbox(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    seller, item_id = await _seller_with_catalog(client)
    store_id = await _store_id(client, auth_headers)
    order = (
        await client.post(
            "/api/v1/orders", json=_order_payload(store_id, item_id), headers=auth_headers
        )
    ).json()

    accepted = await client.post(
        f"/api/v1/seller/orders/{order['id']}/accept", headers=seller
    )
    assert accepted.status_code == 200, accepted.text

    inbox = (await client.get("/api/v1/notifications", headers=auth_headers)).json()
    order_notes = [n for n in inbox["items"] if n["type"] == "order_status"]
    assert len(order_notes) == 1
    assert order_notes[0]["order_id"] == order["id"]
    assert order_notes[0]["title"] == "Order accepted"
