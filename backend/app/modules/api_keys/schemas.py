"""Pydantic schemas for the partner API-key surface."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class ApiKeyIssueRequest(BaseModel):
    """Admin request to mint a partner key."""

    label: str = Field(min_length=1, max_length=120)
    webhook_url: HttpUrl | None = None


class ApiKeyIssuedResponse(BaseModel):
    """Returned once, at issue time — the only time the raw secret is exposed."""

    id: uuid.UUID
    label: str
    api_key: str  # the raw secret; store it now, it is never shown again
    key_prefix: str
    webhook_url: str | None
    webhook_secret: str | None  # sign incoming webhooks with this


class ApiKeyRead(BaseModel):
    """A key's metadata — never includes the secret."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str
    key_prefix: str
    webhook_url: str | None
    revoked_at: datetime | None
    last_used_at: datetime | None
    created_at: datetime


class WebhookConfigUpdate(BaseModel):
    """A partner points (or clears) their status-callback URL."""

    webhook_url: HttpUrl | None = None


class WebhookConfigRead(BaseModel):
    """The partner's current webhook configuration.

    ``webhook_secret`` is returned only when it was just (re)generated, so a
    partner can capture it; a plain read returns ``None`` for it.
    """

    webhook_url: str | None
    webhook_secret: str | None = None
