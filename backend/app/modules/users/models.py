"""User ORM models — the phone-authenticated account and its moderation log."""
from __future__ import annotations

import secrets
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.core.tenancy import TenantScoped
from app.modules.enums import UserRole

PHONE_MAX_LENGTH = 20


def synthetic_phone(prefix: str) -> str:
    """A unique, non-dialable value for the phone-unique ``users`` table.

    Some accounts never sign in with a phone number — partner service accounts
    (API key) and seller portal logins (email + password) — but still need a
    ``User`` row. The random tail is sized to whatever ``prefix`` leaves of the
    column, so a longer prefix can never overflow it in Postgres (SQLite, used
    by the tests, does not enforce ``VARCHAR`` lengths and would let it through).
    """
    tail = PHONE_MAX_LENGTH - len(prefix)
    if tail < 12:
        raise ValueError(f"prefix {prefix!r} leaves too little room to be unique")
    return prefix + secrets.token_hex(tail // 2)


class User(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("tenant_id", "phone", name="uq_users_tenant_phone"),
    )

    # Indexed but *not* unique on its own: OTP login looks a user up by phone
    # before any tenant is known, so the lookup needs the index — but a rider
    # may legitimately ride for two fleets, so the uniqueness that matters is
    # per tenant. See ``__table_args__``.
    phone: Mapped[str] = mapped_column(
        String(PHONE_MAX_LENGTH), index=True, nullable=False
    )
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    role: Mapped[UserRole] = mapped_column(
        str_enum(UserRole, "user_role"), default=UserRole.SENDER, nullable=False
    )
    avatar_initial: Mapped[str | None] = mapped_column(String(2), nullable=True)

    # --- Moderation -------------------------------------------------------
    # An operator can ban either side of the marketplace from the admin console.
    # A banned rider can't go online or accept offers, so they never receive new
    # jobs; a banned sender can't book. Neither can sign in again. The flag lives
    # on the user rather than the rider row so one gate covers both roles and it
    # survives a rider row that hasn't been created yet.
    is_banned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ban_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    banned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # --- Onboarding / walkthrough state -----------------------------------
    # First-run coach marks are shown once and then remembered server-side so a
    # user re-installing or switching devices doesn't see them again. The sender
    # "how to send a package" walkthrough and the rider "how to cash out"
    # walkthrough are each dismissed independently.
    sender_walkthrough_seen: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    rider_cashout_walkthrough_seen: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    # Set the first time a rider completes a delivery, when we send the
    # congratulations push. The app reads it to surface the cash-out walkthrough
    # exactly once, right after that first ride.
    rider_first_ride_celebrated: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    # --- Terms of Service acceptance --------------------------------------
    # The version string the user last accepted, and when. This is the record
    # that the user agreed to a specific version of the terms — the sign-up
    # consent gate reads it to decide whether to (re-)prompt, and it is the
    # audit trail behind the liability terms. NULL means they have never
    # accepted (a brand-new account, gated on first sign-in).
    terms_accepted_version: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )
    terms_accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class UserModerationEvent(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One entry in the append-only moderation log, for a user of either role.

    Every ban and unban writes a row here, so the platform keeps a permanent
    record of *who* moderated *whom*, *why*, and *when* — the ``users.is_banned``
    / ``ban_reason`` fields only hold the latest state, which unbanning clears.
    That history is the evidence of a followed process (the answer to "did you
    act on what you knew about this account?"), so it is never mutated or
    deleted; ``user_id`` is SET NULL if the account is later removed rather than
    cascading the log away with it.
    """

    # The table predates sender moderation, when the log was rider-only. The name
    # is left alone deliberately: renaming it would cost a migration and buy
    # nothing, since the rows were never rider-specific in shape.
    __tablename__ = "rider_moderation_log"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    # 'ban' | 'unban'. A plain string, not a DB enum: a log's value set can grow
    # (warnings, notes) without a schema migration.
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Fingerprint of the admin key that acted — never the key itself.
    actor: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
