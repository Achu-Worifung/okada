"""ORM models for in-trip masked calling.

A :class:`CallSession` is a live proxy bridge between two trip participants (the
rider and the sender, or the rider and a recipient) for one delivery. It records
each party's real number and the masked number they dial — the real numbers stay
server-side and are only ever used to set up the bridge and, later, to reconcile
a provider callback. :class:`CallEvent` rows are the append-only call log kept for
dispute resolution (who called whom, when, and for how long).
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin, _utcnow
from app.core.tenancy import TenantScoped


class CallSession(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A masked call bridge between two participants of one delivery."""

    __tablename__ = "call_sessions"

    delivery_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("deliveries.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # Which drop's recipient this session reaches, for a multi-drop delivery.
    # Null for a rider↔sender session or a single-drop recipient.
    stop_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("delivery_stops.id", ondelete="CASCADE"), nullable=True
    )

    # The provider's session handle (Twilio Proxy Session SID), used to tear the
    # masking down and to match inbound provider callbacks back to this session.
    provider_session_id: Mapped[str] = mapped_column(
        String(64), index=True, nullable=False
    )

    # The two legs. Role is 'rider' | 'sender' | 'recipient'. Phones are the real
    # E.164 numbers (server-side only); proxy is the masked number that party
    # dials to reach the other.
    party_a_role: Mapped[str] = mapped_column(String(16), nullable=False)
    party_a_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    party_a_proxy: Mapped[str] = mapped_column(String(20), nullable=False)
    party_b_role: Mapped[str] = mapped_column(String(16), nullable=False)
    party_b_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    party_b_proxy: Mapped[str] = mapped_column(String(20), nullable=False)

    # 'active' while the bridge is live; 'ended' once the trip completes or is
    # cancelled and the provider session has been closed.
    status: Mapped[str] = mapped_column(String(12), default="active", nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    events: Mapped[list[CallEvent]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="CallEvent.created_at",
    )

    def proxy_for_phone(self, phone: str) -> str | None:
        """The masked number ``phone`` dials to reach the other party."""
        if phone == self.party_a_phone:
            return self.party_a_proxy
        if phone == self.party_b_phone:
            return self.party_b_proxy
        return None


class CallEvent(TenantScoped, UUIDPrimaryKeyMixin, Base):
    """One entry in a session's call log (dispute audit trail)."""

    __tablename__ = "call_events"

    call_session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("call_sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # The provider's call/interaction handle, if the callback carried one.
    provider_call_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    from_role: Mapped[str | None] = mapped_column(String(16), nullable=True)
    to_role: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # Provider-reported outcome: initiated | ringing | in-progress | completed |
    # no-answer | busy | failed | canceled.
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    duration_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now(), nullable=False
    )

    session: Mapped[CallSession] = relationship(back_populates="events")
