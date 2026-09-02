"""Email-address verification tokens for the two portal account types.

One table serves both audiences rather than one per account type. The row points
at its account by ``(audience, account_id)`` and not by a foreign key, because
the parent table is named by the audience discriminator and a column
cannot reference both. The cost is that a deleted account can leave a row
behind; the row is inert (consuming its token finds no account and fails), and
:meth:`EmailVerificationRepository.purge_expired` sweeps it.

The raw token is never stored. What is kept is its SHA-256 digest, exactly as
API keys are kept — a leaked backup should not be a bag of working links.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.core.tenancy import TenantScoped
from app.modules.enums import EmailAudience


class EmailVerification(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "email_verifications"
    __table_args__ = (
        # The lookup the confirm endpoint makes, and the one the resend
        # cooldown makes.
        Index("ix_email_verifications_account", "audience", "account_id"),
    )

    audience: Mapped[EmailAudience] = mapped_column(
        str_enum(EmailAudience, "email_audience"), nullable=False
    )
    # Explicitly typed: with no ForeignKey to borrow the column type from, this
    # is the one place the annotation alone wouldn't settle it portably.
    account_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)

    # The address this token proves, captured at issue time. Kept alongside the
    # account so that changing the account's email invalidates a token in
    # flight — confirming an old link must never verify a new address.
    email: Mapped[str] = mapped_column(String(255), nullable=False)

    token_hash: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    # Set the moment the link is opened. A token is single-use: a mail client
    # that pre-fetches links would otherwise burn it before the human clicks,
    # so the *first* use is what verifies, and a second use of an already-spent
    # token on an already-verified account is treated as success, not failure.
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
