"""Admin-triggered broadcast notifications (title + body to a chosen audience).

Every recipient gets an in-app inbox entry — proven here without FCM configured,
which is exactly the dev/offline default."""
from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.core.config import get_settings

_ADMIN = {"X-Admin-Key": "test-admin-key"}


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


async def test_broadcast_to_everyone_reaches_the_inbox(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    resp = await client.post(
        "/api/v1/admin/notifications",
        headers=_ADMIN,
        json={"title": "We're live!", "body": "OkadaDrop has launched.", "target": "all"},
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["recipient_count"] >= 1

    inbox = (await client.get("/api/v1/notifications", headers=auth_headers)).json()
    announcement = next(n for n in inbox["items"] if n["type"] == "announcement")
    assert announcement["title"] == "We're live!"
    assert inbox["unread"] >= 1


async def test_broadcast_targets_riders_only(
    client: AsyncClient, _admin_key: None
) -> None:
    sender = await _auth(client, "+233240000101")
    rider = await _auth(client, "+233240000102")
    await client.patch("/api/v1/users/me", headers=rider, json={"role": "rider"})

    resp = await client.post(
        "/api/v1/admin/notifications",
        headers=_ADMIN,
        json={"title": "Rider bonus", "body": "Double pay today.", "target": "riders"},
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["recipient_count"] == 1

    rider_inbox = (await client.get("/api/v1/notifications", headers=rider)).json()
    assert any(n["title"] == "Rider bonus" for n in rider_inbox["items"])
    sender_inbox = (await client.get("/api/v1/notifications", headers=sender)).json()
    assert not any(n["title"] == "Rider bonus" for n in sender_inbox["items"])


async def test_broadcast_to_a_region(
    client: AsyncClient, _admin_key: None
) -> None:
    region = (
        await client.post(
            "/api/v1/admin/regions", headers=_ADMIN, json={"name": "Tema", "slug": "tema"}
        )
    ).json()
    rider = await _auth(client, "+233240000103")
    await client.post(
        "/api/v1/riders/region", headers=rider, json={"region_id": region["id"]}
    )

    resp = await client.post(
        "/api/v1/admin/notifications",
        headers=_ADMIN,
        json={
            "title": "Tema update",
            "body": "New pickup hub open.",
            "target": "region",
            "region_id": region["id"],
        },
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["recipient_count"] == 1

    inbox = (await client.get("/api/v1/notifications", headers=rider)).json()
    assert any(n["title"] == "Tema update" for n in inbox["items"])


async def test_region_target_requires_region_id(
    client: AsyncClient, _admin_key: None
) -> None:
    resp = await client.post(
        "/api/v1/admin/notifications",
        headers=_ADMIN,
        json={"title": "x", "body": "y", "target": "region"},
    )
    assert resp.status_code == 422, resp.text


async def test_replaying_an_idempotency_key_does_not_send_twice(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    """The retry-after-timeout path: same key, same response, one delivery.

    An operator on a dropped connection can't tell "never arrived" from
    "committed, response lost", so the safe move has to be to just send again.
    """
    payload = {
        "title": "Fare update",
        "body": "New pricing from Monday.",
        "target": "all",
        "idempotency_key": "op-console-abc123",
    }
    first = await client.post("/api/v1/admin/notifications", headers=_ADMIN, json=payload)
    assert first.status_code == 201, first.text
    assert first.json()["replayed"] is False

    second = await client.post("/api/v1/admin/notifications", headers=_ADMIN, json=payload)
    assert second.status_code == 201, second.text
    assert second.json()["replayed"] is True
    # Same record, not a second fan-out.
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["recipient_count"] == first.json()["recipient_count"]

    inbox = (await client.get("/api/v1/notifications", headers=auth_headers)).json()
    matching = [n for n in inbox["items"] if n["title"] == "Fare update"]
    assert len(matching) == 1


async def test_broadcast_log_lists_sends_newest_first(
    client: AsyncClient, _admin_key: None
) -> None:
    for title in ("First notice", "Second notice"):
        resp = await client.post(
            "/api/v1/admin/notifications",
            headers=_ADMIN,
            json={"title": title, "body": "Body text.", "target": "all"},
        )
        assert resp.status_code == 201, resp.text

    log = await client.get("/api/v1/admin/notifications", headers=_ADMIN)
    assert log.status_code == 200, log.text
    titles = [a["title"] for a in log.json()]
    assert titles[:2] == ["Second notice", "First notice"]
    assert all("recipient_count" in a for a in log.json())


async def test_audience_size_counts_without_sending(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    """The blast radius has to be knowable *before* the irreversible click."""
    resp = await client.get(
        "/api/v1/admin/notifications/audience",
        headers=_ADMIN,
        params={"target": "all"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["recipients"] >= 1

    # Nothing was delivered by asking.
    inbox = (await client.get("/api/v1/notifications", headers=auth_headers)).json()
    assert not any(n["type"] == "announcement" for n in inbox["items"])

    log = (await client.get("/api/v1/admin/notifications", headers=_ADMIN)).json()
    assert log == []
