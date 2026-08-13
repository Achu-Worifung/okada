"""Seller-account ORM model — the login behind a store.

A seller signs in to the web dashboard with email + password (a portal-scoped
session, never a phone OTP), manages their store and catalog, and works their
incoming order queue. The account owns exactly one :class:`~app.modules.stores.models.Store`.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class SellerAccount(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "seller_accounts"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    # Salted PBKDF2 digest with its parameters inline — the same scheme the
    # developer portal uses (:mod:`app.modules.developers.security`). Never a
    # recoverable password.
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    # An optional SMS number for order alerts. A seller works a web dashboard and
    # registers no push tokens, so email + SMS are how a new order reaches them.
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # A service-account ``User`` created at signup. It gives the store a stable
    # platform identity for anything that must be owned by a user row (future
    # seller payouts, seller-owned entities). Deliveries a store's orders spawn
    # are owned by the *customer*, not this user — so an order stays in the
    # customer's tracking/activity.
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )

    # When this seller proved it can read the address it signed up with. NULL
    # until the confirmation link is opened, and the gate on opening the store
    # to customers — a storefront strangers can order from should belong to
    # someone we can actually reach.
    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Operator moderation: a suspended seller cannot sign in or act.
    is_suspended: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    @property
    def is_email_verified(self) -> bool:
        return self.email_verified_at is not None
