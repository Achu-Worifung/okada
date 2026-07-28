"""Data-access layer for masked call sessions and their event log."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.repository import BaseRepository
from app.modules.calls.models import CallEvent, CallSession


class CallSessionRepository(BaseRepository[CallSession]):
    model = CallSession

    async def get_active_between(
        self, delivery_id: uuid.UUID, phone_x: str, phone_y: str
    ) -> CallSession | None:
        """The live session bridging this pair of numbers for this delivery, if any.

        The pair is unordered — whichever party asks first creates it, and the
        other reuses the same bridge — so we match both orderings.
        """
        result = await self.session.execute(
            select(CallSession).where(
                CallSession.delivery_id == delivery_id,
                CallSession.status == "active",
                CallSession.party_a_phone.in_((phone_x, phone_y)),
                CallSession.party_b_phone.in_((phone_x, phone_y)),
            )
        )
        return result.scalars().first()

    async def list_active_for_delivery(
        self, delivery_id: uuid.UUID
    ) -> list[CallSession]:
        result = await self.session.execute(
            select(CallSession).where(
                CallSession.delivery_id == delivery_id,
                CallSession.status == "active",
            )
        )
        return list(result.scalars().all())

    async def list_for_delivery(self, delivery_id: uuid.UUID) -> list[CallSession]:
        """Every session for a delivery (with events) — the dispute log."""
        result = await self.session.execute(
            select(CallSession)
            .where(CallSession.delivery_id == delivery_id)
            .options(selectinload(CallSession.events))
            .order_by(CallSession.created_at.desc())
        )
        return list(result.scalars().all())

    async def get_by_provider_id(self, provider_session_id: str) -> CallSession | None:
        result = await self.session.execute(
            select(CallSession).where(
                CallSession.provider_session_id == provider_session_id
            )
        )
        return result.scalar_one_or_none()

    async def add(self, session: CallSession) -> CallSession:
        self.session.add(session)
        await self.session.flush()
        return session

    async def add_event(self, event: CallEvent) -> CallEvent:
        self.session.add(event)
        await self.session.flush()
        return event
