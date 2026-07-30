"""Tests for outbound webhook signing/sending and admin key issuance."""
from __future__ import annotations

import hashlib
import hmac
import json

import httpx
import pytest
from httpx import AsyncClient

from app.core.config import Settings, get_settings
from app.main import app
from app.modules.api_keys import webhooks


def test_sign_is_verifiable() -> None:
    body = b'{"event":"delivery.delivered"}'
    secret = "s3cr3t"
    signature = webhooks.sign(body, secret)
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert signature == f"sha256={expected}"


async def test_send_posts_signed_event() -> None:
    event = {"event": "delivery.delivered", "delivery_id": "abc", "status": "delivered"}
    secret = "webhook-secret"
    captured: dict[str, httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        return httpx.Response(200, json={"ok": True})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await webhooks.send(
            url="https://example.com/hook", event=event, secret=secret, client=client
        )

    request = captured["request"]
    assert request.headers["Content-Type"] == "application/json"
    # The signature header must verify against the exact bytes sent.
    assert request.headers[webhooks.SIGNATURE_HEADER] == webhooks.sign(
        request.content, secret
    )
    assert json.loads(request.content) == event


async def test_send_raises_on_error_status() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(httpx.HTTPStatusError):
            await webhooks.send(
                url="https://example.com/hook",
                event={"event": "x"},
                secret="s",
                client=client,
            )


# --- Admin issuance -----------------------------------------------------------

_ADMIN = {"X-Admin-Key": "test-admin-secret"}


async def test_admin_issues_working_key(client: AsyncClient) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(
        admin_api_key="test-admin-secret"
    )
    try:
        issued = await client.post(
            "/api/v1/admin/api-keys",
            json={"label": "Acme", "webhook_url": "https://acme.test/hook"},
            headers=_ADMIN,
        )
        assert issued.status_code == 201, issued.text
        body = issued.json()
        assert body["api_key"].startswith("sk_live_")
        assert body["key_prefix"] == body["api_key"][:14]
        assert body["webhook_secret"]  # set because a webhook_url was given

        # The freshly-minted key authenticates against the partner API.
        me = await client.get(
            "/api/v1/partner/deliveries",
            headers={"Authorization": f"Bearer {body['api_key']}"},
        )
        assert me.status_code == 200
        assert me.json() == []

        # It shows up in the admin list (metadata only — never the secret).
        listed = await client.get("/api/v1/admin/api-keys", headers=_ADMIN)
        assert listed.status_code == 200
        rows = listed.json()
        assert any(r["key_prefix"] == body["key_prefix"] for r in rows)
        assert "api_key" not in rows[0]

        # Revoking it locks the key out.
        revoked = await client.delete(
            f"/api/v1/admin/api-keys/{body['id']}", headers=_ADMIN
        )
        assert revoked.status_code == 200
        assert revoked.json()["revoked_at"] is not None
        after = await client.get(
            "/api/v1/partner/deliveries",
            headers={"Authorization": f"Bearer {body['api_key']}"},
        )
        assert after.status_code == 401
    finally:
        app.dependency_overrides.pop(get_settings, None)


async def test_admin_requires_key(client: AsyncClient) -> None:
    # No X-Admin-Key configured (default) → the guard forbids issuance.
    response = await client.post(
        "/api/v1/admin/api-keys", json={"label": "Acme"}, headers=_ADMIN
    )
    assert response.status_code == 403
