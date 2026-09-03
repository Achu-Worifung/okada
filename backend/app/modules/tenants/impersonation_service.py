"""Starting, ending and auditing a support switch between fleets.

Slice 3 bound the ``X-Admin-Key`` surface to the founding tenant, which is
correct and also makes it useless the moment a second fleet exists: our own
operations console would answer every question about the wrong company. This is
how it crosses over, and the shape of it is the whole point.

**A header alone is never a tenant switch.** ``X-Tenant`` is honoured only while
a live, reasoned, time-boxed row exists in ``impersonation_sessions`` for the key
making the request. So the audit row is not an afterthought record of the switch
— it is the thing that authorises it, and there is no path that reads another
fleet's data without first writing down who is doing it and why.

See :mod:`app.modules.tenants.impersonation` for why that table is global.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.modules.tenants.impersonation import ImpersonationSession
from app.modules.tenants.models import Tenant

#: Long enough to answer a support question, short enough that walking away from
#: the laptop is not a data-protection incident.
IMPERSONATION_TTL = timedelta(minutes=30)


class ImpersonationStart(BaseModel):
    """Free text, and required. Not a dropdown.

    "Why were you in this fleet's data on the 4th?" should have an answer that
    was written before the question was asked, and a fixed list of reasons is
    just a slower way of writing nothing.
    """

    reason: str = Field(min_length=10, max_length=500)


class ImpersonationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    actor: str
    reason: str
    created_at: datetime
    expires_at: datetime
    ended_at: datetime | None = None


class ImpersonationService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def start(
        self, tenant_id: uuid.UUID, *, actor: str, reason: str
    ) -> ImpersonationSession:
        tenant = await self._session.get(Tenant, tenant_id)
        if tenant is None:
            raise NotFoundError("Fleet not found.")
        now = datetime.now(UTC)
        # End any switch this actor already holds. One at a time, so "which
        # fleet am I looking at" always has one answer — two live rows would
        # make the X-Tenant header ambiguous and the audit trail unreadable.
        for live in await self._live_for(actor):
            live.ended_at = now
        record = ImpersonationSession(
            tenant_id=tenant_id,
            actor=actor,
            reason=reason.strip(),
            expires_at=now + IMPERSONATION_TTL,
        )
        self._session.add(record)
        await self._session.flush()
        return record

    async def end(self, actor: str) -> int:
        """Stop looking, before the clock does it. Returns how many were ended."""
        now = datetime.now(UTC)
        rows = await self._live_for(actor)
        for row in rows:
            row.ended_at = now
        return len(rows)

    async def active_tenant(self, actor: str, tenant_id: uuid.UUID) -> bool:
        """Whether this actor may currently read that fleet.

        The gate the ``X-Tenant`` header passes through. A header naming a fleet
        nobody opened a session for is simply ignored — not an error, because an
        error would confirm the fleet exists.
        """
        return any(row.tenant_id == tenant_id for row in await self._live_for(actor))

    async def for_tenant(self, tenant_id: uuid.UUID) -> list[ImpersonationSession]:
        """Every time we looked at this fleet, for the fleet to read.

        The difference between a support tool and a back door, and the thing
        worth being able to say when a customer asks what stops us reading their
        business.
        """
        found = await self._session.execute(
            select(ImpersonationSession)
            .where(ImpersonationSession.tenant_id == tenant_id)
            .order_by(ImpersonationSession.created_at.desc())
            .limit(100)
        )
        return list(found.scalars().all())

    async def _live_for(self, actor: str) -> list[ImpersonationSession]:
        now = datetime.now(UTC)
        found = await self._session.execute(
            select(ImpersonationSession).where(
                ImpersonationSession.actor == actor,
                ImpersonationSession.ended_at.is_(None),
            )
        )
        # Expiry is checked in Python rather than SQL because ``is_live``
        # already owns the naive/aware datetime guard SQLite forces on us, and
        # two implementations of "is this still open" would eventually disagree.
        return [row for row in found.scalars().all() if row.is_live(now)]
