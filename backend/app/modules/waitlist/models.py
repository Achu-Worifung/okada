"""Launch waitlist ORM model.

A :class:`WaitlistEntry` is one person who asked to be told when OkadaDrop opens
in their city, from the marketing site's "Reserve your spot" form. It is
deliberately not a :class:`~app.modules.users.models.User`: nobody here has an
account yet, and most never verify a phone number — this is a mailing list with
a role attached, kept apart from the tables that grant access to anything.
"""
from __future__ import annotations

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.modules.enums import WaitlistRole


class WaitlistEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "waitlist_entries"

    # One row per address. Signing up twice is the common case, not an error —
    # people forget, or come back to switch from buyer to seller — so the email
    # is the identity and a second submission updates the row it finds.
    email: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, index=True
    )
    role: Mapped[WaitlistRole] = mapped_column(
        str_enum(WaitlistRole, "waitlist_role"), nullable=False
    )
    first_name: Mapped[str] = mapped_column(String(80), nullable=False)
    last_name: Mapped[str] = mapped_column(String(80), nullable=False)
    # WhatsApp number. Optional: the launch invite goes by email regardless, and
    # a required phone field costs more signups than the extra channel is worth.
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Where the signup came from ("web", a campaign tag). Free text, because the
    # set of places we advertise changes faster than an enum should.
    source: Mapped[str | None] = mapped_column(String(40), nullable=True)
