"""Build, sign and send outbound delivery webhooks.

The payload is the delivery's public representation (the same ``DeliveryRead`` the
REST API returns) wrapped in a small event envelope. It is signed with HMAC-SHA256
over the exact JSON bytes using the partner's ``webhook_secret`` and sent in the
``X-Soma-Signature: sha256=<hex>`` header — the inverse of how the inbound Paystack
webhook is verified. Partners recompute the HMAC over the raw body to authenticate.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime

import httpx

from app.modules.deliveries.schemas import DeliveryRead

SIGNATURE_HEADER = "X-Soma-Signature"


def build_event(delivery: DeliveryRead, status: str) -> dict:
    """The webhook envelope for one delivery status change."""
    return {
        "event": f"delivery.{status}",
        "delivery_id": str(delivery.id),
        "status": status,
        "occurred_at": datetime.now(UTC).isoformat(),
        "data": delivery.model_dump(mode="json"),
    }


def encode(event: dict) -> bytes:
    """Serialise an event to the exact bytes that get signed and sent."""
    return json.dumps(event, separators=(",", ":")).encode()


def sign(body: bytes, secret: str) -> str:
    """``sha256=<hex>`` HMAC of the body under the partner's secret."""
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


async def send(
    *, url: str, event: dict, secret: str, client: httpx.AsyncClient
) -> httpx.Response:
    """POST a signed event to the partner's callback URL.

    Raises for a non-2xx response so the Celery task retries.
    """
    body = encode(event)
    response = await client.post(
        url,
        content=body,
        headers={
            "Content-Type": "application/json",
            SIGNATURE_HEADER: sign(body, secret),
        },
    )
    response.raise_for_status()
    return response
