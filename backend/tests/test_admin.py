"""Admin console: metrics, live orders, driver roster and document review.

The admin surface is guarded by the shared ``X-Admin-Key`` secret and reaches
across aggregates (a delivery + both its users, a driver + documents + earnings),
so these tests seed a sender, a rider and an order and assert the joined views.
"""
from __future__ import annotations

import io
import uuid

import pytest
from httpx import AsyncClient

from app.core.config import get_settings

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

# A 1x1 PNG — smallest valid image the content-type check accepts.
_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000a49444154789c6360000002000154a24f200000000049454e44ae426082"
)
_REQUIRED = ["ghana_card", "license", "insurance", "selfie"]


@pytest.fixture
def _admin_key(monkeypatch: pytest.MonkeyPatch):
    get_settings.cache_clear()
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")
    yield
    get_settings.cache_clear()


@pytest.fixture
def _admin_key_live(monkeypatch: pytest.MonkeyPatch):
    """Admin key set *and* providers live, so uploads stay pending for review."""
    get_settings.cache_clear()
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")
    monkeypatch.setenv("PROVIDERS_LIVE", "true")
    yield
    get_settings.cache_clear()


async def _auth(client: AsyncClient, phone: str) -> dict[str, str]:
    await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    resp = await client.post(
        "/api/v1/auth/otp/verify", json={"phone": phone, "code": "000000"}
    )
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _become_rider(client: AsyncClient, headers: dict[str, str]) -> None:
    resp = await client.patch(
        "/api/v1/users/me", headers=headers, json={"role": "rider", "name": "Kofi Rider"}
    )
    assert resp.status_code == 200, resp.text


async def _upload_all(client: AsyncClient, headers: dict[str, str]) -> None:
    for doc_type in _REQUIRED:
        resp = await client.put(
            f"/api/v1/riders/verification/documents/{doc_type}",
            files={"file": ("doc.png", io.BytesIO(_PNG), "image/png")},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text


# --- Auth guard -----------------------------------------------------------


async def test_admin_requires_key_when_unconfigured(client: AsyncClient) -> None:
    # No ADMIN_API_KEY in the environment → the whole surface is closed.
    resp = await client.get("/api/v1/admin/overview")
    assert resp.status_code == 403


async def test_admin_rejects_wrong_key(
    client: AsyncClient, _admin_key: None
) -> None:
    resp = await client.get("/api/v1/admin/overview", headers={"X-Admin-Key": "nope"})
    assert resp.status_code == 403


# --- Overview -------------------------------------------------------------


async def test_overview_counts_orders_and_people(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)

    resp = await client.get("/api/v1/admin/overview", headers=_ADMIN)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total_deliveries"] == 1
    assert body["pending_deliveries"] == 1
    assert body["deliveries_today"] == 1
    assert body["total_users"] >= 1
    assert body["status_breakdown"]["pending"] == 1
    # Nothing delivered yet.
    assert body["revenue_total"] == 0.0
    assert body["average_fare"] == 0.0


# --- Live orders ----------------------------------------------------------


async def test_list_deliveries_joins_sender(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    await client.patch("/api/v1/users/me", headers=auth_headers, json={"name": "Yaa Sender"})
    created = (
        await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    ).json()

    resp = await client.get("/api/v1/admin/deliveries", headers=_ADMIN)
    assert resp.status_code == 200, resp.text
    page = resp.json()
    assert page["total"] == 1
    row = page["items"][0]
    assert row["id"] == created["id"]
    assert row["sender_name"] == "Yaa Sender"
    assert row["recipient_name"] == "Ama Mensah"


async def test_deliveries_status_filter_and_search(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)

    # Filter that matches nothing.
    empty = await client.get(
        "/api/v1/admin/deliveries", params={"status": "delivered"}, headers=_ADMIN
    )
    assert empty.json()["total"] == 0

    # Filter that matches, plus a recipient search.
    hit = await client.get(
        "/api/v1/admin/deliveries",
        params={"status": "pending", "q": "Ama"},
        headers=_ADMIN,
    )
    assert hit.json()["total"] == 1

    miss = await client.get(
        "/api/v1/admin/deliveries", params={"q": "nobody-by-this-name"}, headers=_ADMIN
    )
    assert miss.json()["total"] == 0


async def test_deliveries_search_by_sender_counts_consistently(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    # A search that matches only via the sender join must be reflected in the
    # page total too — otherwise total=0 while items has a row and the UI can't
    # paginate. (Regression: count query used to omit the sender/rider joins.)
    await client.patch(
        "/api/v1/users/me", headers=auth_headers, json={"name": "Yaa Sender"}
    )
    await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)

    resp = await client.get(
        "/api/v1/admin/deliveries", params={"q": "Yaa Sender"}, headers=_ADMIN
    )
    assert resp.status_code == 200, resp.text
    page = resp.json()
    assert page["total"] == len(page["items"]) == 1


async def test_delivery_detail_has_timeline(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    created = (
        await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    ).json()

    resp = await client.get(
        f"/api/v1/admin/deliveries/{created['id']}", headers=_ADMIN
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["id"] == created["id"]
    assert body["base_fare"] > 0
    assert body["events"][0]["status"] == "pending"


# --- Drivers --------------------------------------------------------------


async def test_driver_roster_lists_riders(
    client: AsyncClient, _admin_key: None
) -> None:
    rider = await _auth(client, "+233241112222")
    await _become_rider(client, rider)

    resp = await client.get("/api/v1/admin/drivers", headers=_ADMIN)
    assert resp.status_code == 200, resp.text
    page = resp.json()
    assert page["total"] == 1
    driver = page["items"][0]
    assert driver["name"] == "Kofi Rider"
    assert driver["phone"] == "+233241112222"
    # No documents uploaded yet → incomplete.
    assert driver["verification_status"] == "incomplete"
    assert driver["completed_deliveries"] == 0


async def test_review_driver_document_flow(
    client: AsyncClient, _admin_key_live: None
) -> None:
    rider = await _auth(client, "+233243334444")
    await _become_rider(client, rider)
    await _upload_all(client, rider)

    # All docs in, none reviewed → pending, and the overview counts it.
    page = (await client.get("/api/v1/admin/drivers", headers=_ADMIN)).json()
    driver = page["items"][0]
    assert driver["verification_status"] == "pending"
    assert len(driver["documents"]) == len(_REQUIRED)

    overview = (await client.get("/api/v1/admin/overview", headers=_ADMIN)).json()
    assert overview["pending_verifications"] == 1

    # Reject one document → the driver needs to act.
    doc = driver["documents"][0]
    rej = await client.post(
        f"/api/v1/admin/drivers/documents/{doc['id']}/review",
        json={"status": "rejected", "note": "Blurry — retake in daylight."},
        headers=_ADMIN,
    )
    assert rej.status_code == 200, rej.text
    assert rej.json()["status"] == "rejected"

    detail = (
        await client.get(
            f"/api/v1/admin/drivers/{driver['user_id']}", headers=_ADMIN
        )
    ).json()
    assert detail["verification_status"] == "action_needed"

    # Approve every document → the driver is verified.
    for d in detail["documents"]:
        await client.post(
            f"/api/v1/admin/drivers/documents/{d['id']}/review",
            json={"status": "approved"},
            headers=_ADMIN,
        )
    detail = (
        await client.get(
            f"/api/v1/admin/drivers/{driver['user_id']}", headers=_ADMIN
        )
    ).json()
    assert detail["verification_status"] == "approved"


async def test_driver_document_file_served(
    client: AsyncClient, _admin_key_live: None
) -> None:
    rider = await _auth(client, "+233245556666")
    await _become_rider(client, rider)
    await _upload_all(client, rider)

    page = (await client.get("/api/v1/admin/drivers", headers=_ADMIN)).json()
    doc = page["items"][0]["documents"][0]
    resp = await client.get(
        f"/api/v1/admin/drivers/documents/{doc['id']}/file", headers=_ADMIN
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"


# --- Ban enforcement + moderation log -------------------------------------


async def _verified_rider(client: AsyncClient, phone: str) -> tuple[dict[str, str], str]:
    """A rider who has passed verification (auto-approved in dev), plus their id."""
    headers = await _auth(client, phone)
    await _become_rider(client, headers)
    await _upload_all(client, headers)
    user_id = (await client.get("/api/v1/users/me", headers=headers)).json()["id"]
    return headers, user_id


async def test_banned_rider_cannot_accept_a_job(
    client: AsyncClient, _admin_key: None
) -> None:
    # Defence in depth: accepting is what puts a rider on the road, so a ban is
    # re-checked there — a direct call is refused even for a delivery that
    # doesn't exist.
    headers, user_id = await _verified_rider(client, "+233245550101")
    await client.post(
        f"/api/v1/admin/drivers/{user_id}/ban",
        json={"reason": "Reckless riding reported"},
        headers=_ADMIN,
    )
    resp = await client.post(
        f"/api/v1/riders/offers/{uuid.uuid4()}/accept", headers=headers
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["details"]["reason"] == "banned"


async def test_banned_rider_is_told_why_on_their_profile(
    client: AsyncClient, _admin_key: None
) -> None:
    headers, user_id = await _verified_rider(client, "+233245550102")

    before = (await client.get("/api/v1/users/me", headers=headers)).json()
    assert before["is_banned"] is False
    assert before["ban_reason"] is None

    await client.post(
        f"/api/v1/admin/drivers/{user_id}/ban",
        json={"reason": "Reckless riding reported"},
        headers=_ADMIN,
    )
    after = (await client.get("/api/v1/users/me", headers=headers)).json()
    assert after["is_banned"] is True
    assert after["ban_reason"] == "Reckless riding reported"


async def test_moderation_log_records_ban_and_unban(
    client: AsyncClient, _admin_key: None
) -> None:
    _, user_id = await _verified_rider(client, "+233245550103")

    empty = await client.get(
        f"/api/v1/admin/drivers/{user_id}/moderation", headers=_ADMIN
    )
    assert empty.status_code == 200, empty.text
    assert empty.json() == []

    await client.post(
        f"/api/v1/admin/drivers/{user_id}/ban",
        json={"reason": "Reckless riding reported"},
        headers=_ADMIN,
    )
    await client.post(f"/api/v1/admin/drivers/{user_id}/unban", headers=_ADMIN)

    history = (
        await client.get(
            f"/api/v1/admin/drivers/{user_id}/moderation", headers=_ADMIN
        )
    ).json()
    # Newest first: the unban, then the ban that carries the reason.
    assert [e["action"] for e in history] == ["unban", "ban"]
    assert history[1]["reason"] == "Reckless riding reported"
    assert history[0]["reason"] is None
    assert all(e["actor"] and e["actor"] != "unknown" for e in history)


async def test_unban_clears_live_state_but_keeps_the_log(
    client: AsyncClient, _admin_key: None
) -> None:
    _, user_id = await _verified_rider(client, "+233245550104")
    await client.post(
        f"/api/v1/admin/drivers/{user_id}/ban",
        json={"reason": "Under review"},
        headers=_ADMIN,
    )
    await client.post(f"/api/v1/admin/drivers/{user_id}/unban", headers=_ADMIN)

    driver = (
        await client.get(f"/api/v1/admin/drivers/{user_id}", headers=_ADMIN)
    ).json()
    assert driver["is_banned"] is False
    assert driver["ban_reason"] is None

    history = (
        await client.get(
            f"/api/v1/admin/drivers/{user_id}/moderation", headers=_ADMIN
        )
    ).json()
    assert any(
        e["action"] == "ban" and e["reason"] == "Under review" for e in history
    )
