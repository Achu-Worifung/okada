"""API-key ORM model — a partner's credential for the programmatic API.

The raw secret is shown to the partner exactly once at issue time; only its
SHA-256 hash is stored here, so a leaked database never yields a usable key.
Each key belongs to a partner service-account ``User`` (``user_id``); deliveries
that partner books are owned by that user, keeping them owner-scoped like any
other sender's. Keys minted through the developer portal also carry the
``account_id`` of the login that owns them, and every key on one account shares
that account's single service-account user — so rotating a key keeps the
partner's delivery history intact.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.core.tenancy import TenantScoped


class ApiKey(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "api_keys"

    # The partner service-account this key authenticates as. Deliveries booked
    # with the key are owned by this user.
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # The developer-portal account that minted this key, when it was minted
    # self-serve. NULL for keys an operator issued through the admin endpoints,
    # which have no portal login attached.
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("developer_accounts.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    # First chars of the raw key (e.g. ``sk_live_a1b2c3``), shown so a partner
    # can tell their keys apart without ever exposing the secret.
    key_prefix: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    # SHA-256 hex digest of the full raw key — the only copy of the secret.
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)

    # Outbound webhook: where delivery status events are POSTed, and the secret
    # used to HMAC-sign them so the partner can verify authenticity.
    webhook_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    webhook_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None
