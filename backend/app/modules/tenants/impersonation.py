"""The record of us looking at a fleet's data.

Our own operations console has to cross tenants — answering "why did this job
not dispatch?" for a customer means reading their rows. That makes it the one
code path in the system deliberately exempt from the isolation everything else
enforces, and therefore the likeliest place for a leak to start (risk D10).

Three properties make that acceptable rather than merely convenient:

**It is time-boxed.** A switch expires. Nobody is left holding another company's
data because they closed a tab three weeks ago.

**It requires a reason, in writing.** Not a dropdown — free text, stored. "Why
were you in this fleet's data on the 4th?" should have an answer that was
recorded before the question was asked, not reconstructed after.

**It is visible to the tenant.** A fleet can see when we looked and why. That is
the difference between a support tool and a back door, and it is the thing worth
being able to say when someone asks what stops us reading their business.

This table is deliberately **global**, not tenant-scoped: it records our staff
crossing *between* fleets, so filing it under one of them would be incoherent —
and a fleet must be able to read its own row without being able to hide it.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class ImpersonationSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "impersonation_sessions"

    # Which fleet was looked at. RESTRICT rather than CASCADE: deleting a
    # churned tenant must not take the record of who read their data with it.
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    # Who looked. The admin surface authenticates with a shared key rather than
    # accounts, so this is the same 12-character key fingerprint the settings
    # audit uses — it identifies the key, not a person, and that limit is worth
    # stating plainly rather than implying more accountability than exists.
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    def is_live(self, now: datetime) -> bool:
        expires = self.expires_at
        if expires.tzinfo is None:  # SQLite returns naive datetimes
            expires = expires.replace(tzinfo=UTC)
        return self.ended_at is None and expires > now
