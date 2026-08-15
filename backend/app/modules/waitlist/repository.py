"""Data access for the pre-launch waitlist."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.waitlist.models import WaitlistEntry


class WaitlistRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_email(self, email: str) -> WaitlistEntry | None:
        stmt = select(WaitlistEntry).where(WaitlistEntry.email == email)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    def add(self, entry: WaitlistEntry) -> WaitlistEntry:
        self.session.add(entry)
        return entry

    async def position_of(self, entry: WaitlistEntry) -> int:
        """Where this entry sits in the queue, counting from 1.

        Ordered by signup time, so someone's place never moves once they have
        it. Ties on ``created_at`` are broken by id — two rows written in the
        same millisecond still get distinct positions rather than sharing one.
        """
        stmt = select(func.count()).select_from(WaitlistEntry).where(
            (WaitlistEntry.created_at < entry.created_at)
            | (
                (WaitlistEntry.created_at == entry.created_at)
                & (WaitlistEntry.id <= entry.id)
            )
        )
        return int((await self.session.execute(stmt)).scalar_one())
