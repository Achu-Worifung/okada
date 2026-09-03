"""A person who signs into a fleet's console.

Was ``DeveloperAccount``: an email-and-password login that existed to mint API
keys. The pivot re-aims it rather than replacing it — the console login *is*
that login, and it already carries everything a fleet operator needs (PBKDF2
hashing off the event loop, email verification, auth rate limiting). What it
gains is a tenant and a role.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.core.tenancy import TenantScoped
from app.modules.enums import FleetRole


class FleetUser(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "fleet_users"
    __table_args__ = (
        UniqueConstraint("tenant_id", "email", name="uq_fleet_users_tenant_email"),
    )

    # Indexed but not globally unique: one person may run a fleet and work for
    # another, and the same address at two fleets is two accounts. Uniqueness is
    # per tenant, like a rider's phone number.
    email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    # Salted PBKDF2 digest with its parameters inline — see
    # :mod:`app.modules.fleet.security`. Never a recoverable password.
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    company: Mapped[str] = mapped_column(String(120), nullable=False)

    # What this person may do in the console. The first account created for a
    # fleet is its OWNER; everyone after is invited into a role by them.
    role: Mapped[FleetRole] = mapped_column(
        str_enum(FleetRole, "fleet_role"),
        default=FleetRole.OWNER,
        server_default=FleetRole.OWNER.value,
        nullable=False,
    )

    # The partner service-account every key on this account authenticates as.
    # Deliveries booked through the Partner API are owned by this user, which is
    # what makes them visible to the whole account rather than to one key.
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )

    # When this account proved it can read the address it signed up with. NULL
    # until the confirmation link is opened, and the gate on minting an API key
    # — live credentials do not go to an address nobody has answered.
    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    @property
    def is_email_verified(self) -> bool:
        return self.email_verified_at is not None


class FleetSession(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One signed-in console browser.

    A row rather than a claim, so a session can be *ended*. Removing a
    dispatcher from a fleet, or answering a stolen laptop, is one UPDATE here;
    with the thirty-day JWT this replaces, neither took effect until expiry.

    Only the hash is stored. A dump of this table is a list of digests that
    cannot be replayed. ``token_prefix`` exists so the Team page can show a
    person which of their sessions is which without holding anything usable.
    """

    __tablename__ = "fleet_sessions"

    fleet_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fleet_users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    token_hash: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    token_prefix: Mapped[str] = mapped_column(String(20), nullable=False)

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    # Set when the session ends: signing out, an owner revoking it, or a
    # password change. Kept rather than deleted, so "who was signed in when
    # this happened" is still answerable afterwards.
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Enough to recognise a session on the Team page — "Chrome on Windows, from
    # an address ending 41" — without keeping a browsing history or a raw IP.
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    def is_live(self, now: datetime) -> bool:
        # SQLite hands back naive datetimes where PostgreSQL hands back aware
        # ones, and comparing the two raises. Same guard the rest of the
        # codebase uses (see modules/riders/service.py, modules/disputes/window.py).
        expires = self.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        return self.revoked_at is None and expires > now
