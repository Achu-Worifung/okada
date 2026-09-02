"""Developer-account ORM model — the login behind a partner's API keys."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.core.tenancy import TenantScoped


class DeveloperAccount(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "developer_accounts"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    # Salted PBKDF2 digest with its parameters inline — see
    # :mod:`app.modules.developers.security`. Never a recoverable password.
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    company: Mapped[str] = mapped_column(String(120), nullable=False)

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
