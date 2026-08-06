"""User ORM model — phone-authenticated account with a role."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.modules.enums import UserRole


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    phone: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    role: Mapped[UserRole] = mapped_column(
        str_enum(UserRole, "user_role"), default=UserRole.SENDER, nullable=False
    )
    avatar_initial: Mapped[str | None] = mapped_column(String(2), nullable=True)

    # --- Moderation -------------------------------------------------------
    # An operator can ban a rider from working (see the admin console). A banned
    # rider can't go online or accept offers, so they never receive new jobs; the
    # flag lives on the user (not the rider row) so the same gate can extend to
    # senders later and survives a rider row that hasn't been created yet.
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
