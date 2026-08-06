"""Rider verification: document upload, status derivation, gating, admin review."""
from __future__ import annotations

import io
import uuid

import pytest
from httpx import AsyncClient

# A 1x1 PNG — smallest valid image the content-type check will accept.
_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000a49444154789c6360000002000154a24f200000000049454e44ae426082"
)

_REQUIRED = ["ghana_card", "license", "insurance", "selfie"]


def _file(name: str = "doc.png") -> dict:
    return {"file": (name, io.BytesIO(_PNG), "image/png")}


async def _upload_all(client: AsyncClient, headers: dict[str, str]) -> None:
    for doc_type in _REQUIRED:
        resp = await client.put(
            f"/api/v1/riders/verification/documents/{doc_type}",
            files=_file(),
            headers=headers,
        )
        assert resp.status_code == 200, resp.text


async def test_new_rider_starts_incomplete(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    resp = await client.get("/api/v1/riders/verification", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "incomplete"
    assert body["documents"] == []
    assert set(body["missing"]) == set(_REQUIRED)


async def test_dev_mode_auto_approves_uploads(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    # First upload leaves us still incomplete (more docs required)...
    first = await client.put(
        "/api/v1/riders/verification/documents/license",
        files=_file(),
        headers=auth_headers,
    )
    assert first.status_code == 200
    assert first.json()["status"] == "approved"  # dev auto-approve
    mid = (await client.get("/api/v1/riders/verification", headers=auth_headers)).json()
    assert mid["status"] == "incomplete"
    assert "license" not in mid["missing"]

    # ...uploading the full set flips the whole rider to approved.
    await _upload_all(client, auth_headers)
    done = (await client.get("/api/v1/riders/verification", headers=auth_headers)).json()
    assert done["status"] == "approved"
    assert done["missing"] == []


async def test_rejects_unsupported_file_type(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    resp = await client.put(
        "/api/v1/riders/verification/documents/selfie",
        files={"file": ("evil.exe", io.BytesIO(b"MZ..."), "application/x-msdownload")},
        headers=auth_headers,
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"


async def test_unverified_rider_cannot_go_online(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    await client.patch(
        "/api/v1/users/me", json={"role": "rider"}, headers=auth_headers
    )
    resp = await client.post(
        "/api/v1/riders/online",
        json={"is_online": True, "current_lat": 5.556, "current_lng": -0.182},
        headers=auth_headers,
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["details"]["reason"] == "verification_required"


async def test_verified_rider_can_go_online(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    await _upload_all(client, auth_headers)  # auto-approved in dev
    resp = await client.post(
        "/api/v1/riders/online",
        json={"is_online": True, "current_lat": 5.556, "current_lng": -0.182},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["is_online"] is True


async def test_unverified_rider_cannot_accept_a_job(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    # Defence in depth: accepting is what puts a rider on the road, so the gate
    # fires before any job logic — a direct call is refused up front, even for a
    # delivery that doesn't exist.
    resp = await client.post(
        f"/api/v1/riders/offers/{uuid.uuid4()}/accept", headers=auth_headers
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["details"]["reason"] == "verification_required"


async def test_going_offline_never_requires_verification(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    resp = await client.post(
        "/api/v1/riders/online",
        json={"is_online": False},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["is_online"] is False


async def test_own_document_file_is_served_back(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    up = await client.put(
        "/api/v1/riders/verification/documents/ghana_card",
        files=_file(),
        headers=auth_headers,
    )
    document_id = up.json()["id"]
    resp = await client.get(
        f"/api/v1/riders/verification/documents/{document_id}/file",
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
    assert resp.content == _PNG


@pytest.fixture
def _providers_live(monkeypatch: pytest.MonkeyPatch):
    """Marks the app as live so uploads require real admin review, and sets an
    admin key. Clears the settings cache on the way in and out."""
    from app.core.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("PROVIDERS_LIVE", "true")
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")
    yield
    get_settings.cache_clear()


async def test_admin_review_flow_when_live(
    client: AsyncClient, auth_headers: dict[str, str], _providers_live: None
) -> None:
    # Live mode: uploads stay pending until an admin reviews them.
    await _upload_all(client, auth_headers)
    dash = (await client.get("/api/v1/riders/verification", headers=auth_headers)).json()
    assert dash["status"] == "pending"

    license_doc = next(d for d in dash["documents"] if d["type"] == "license")
    admin = {"X-Admin-Key": "test-admin-key"}

    # Reject one → the rider is told action is needed and must re-upload it.
    rej = await client.post(
        f"/api/v1/admin/verification/documents/{license_doc['id']}/review",
        json={"status": "rejected", "note": "Blurry — retake in daylight."},
        headers=admin,
    )
    assert rej.status_code == 200
    dash = (await client.get("/api/v1/riders/verification", headers=auth_headers)).json()
    assert dash["status"] == "action_needed"
    assert "license" in dash["missing"]

    # Wrong/absent admin key is forbidden.
    forbidden = await client.post(
        f"/api/v1/admin/verification/documents/{license_doc['id']}/review",
        json={"status": "approved"},
        headers={"X-Admin-Key": "wrong"},
    )
    assert forbidden.status_code == 403

    # Re-upload (back to pending) then approve everything → approved.
    await client.put(
        "/api/v1/riders/verification/documents/license",
        files=_file(),
        headers=auth_headers,
    )
    dash = (await client.get("/api/v1/riders/verification", headers=auth_headers)).json()
    for doc in dash["documents"]:
        await client.post(
            f"/api/v1/admin/verification/documents/{doc['id']}/review",
            json={"status": "approved"},
            headers=admin,
        )
    dash = (await client.get("/api/v1/riders/verification", headers=auth_headers)).json()
    assert dash["status"] == "approved"


@pytest.fixture
def _verification_disabled(monkeypatch: pytest.MonkeyPatch):
    """Switches the verification gate off the way a testing deployment would —
    with providers live, so the two flags are seen to be independent."""
    from app.core.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("REQUIRE_RIDER_VERIFICATION", "false")
    monkeypatch.setenv("PROVIDERS_LIVE", "true")
    yield
    get_settings.cache_clear()


async def test_gate_off_lets_rider_online_with_no_documents(
    client: AsyncClient, auth_headers: dict[str, str], _verification_disabled: None
) -> None:
    dash = (await client.get("/api/v1/riders/verification", headers=auth_headers)).json()
    assert dash["status"] == "approved"
    assert dash["documents"] == []
    assert dash["missing"] == []

    resp = await client.post(
        "/api/v1/riders/online",
        json={"is_online": True, "current_lat": 5.556, "current_lng": -0.182},
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["is_online"] is True


async def test_gate_off_is_ignored_in_production(
    client: AsyncClient,
    auth_headers: dict[str, str],
    _verification_disabled: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("ENVIRONMENT", "production")
    # Production also means somewhere durable to put uploads — a process without
    # it refuses to start, so a test pretending to be production has to supply
    # one or it is pretending to be a deployment that could never exist. No blob
    # is written here; only the client is constructed.
    monkeypatch.setenv(
        "AZURE_STORAGE_CONNECTION_STRING",
        "DefaultEndpointsProtocol=https;AccountName=test;"
        "AccountKey=Zm9vYmFy;EndpointSuffix=core.windows.net",
    )

    resp = await client.post(
        "/api/v1/riders/online",
        json={"is_online": True, "current_lat": 5.556, "current_lng": -0.182},
        headers=auth_headers,
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["details"]["reason"] == "verification_required"
