"""Data access for developer accounts."""
from __future__ import annotations

from sqlalchemy import select

from app.core.repository import BaseRepository
from app.modules.fleet.models import FleetUser


class FleetUserRepository(BaseRepository[FleetUser]):
    model = FleetUser

    async def list_all(self) -> list[FleetUser]:
        """Every console user in this fleet, oldest first.

        Unpaginated on purpose. A fleet's console seats are counted in tens even
        on the top tier, and the two questions this answers — "who is in here"
        and "is there another owner" — are both wrong if they see only a page.
        """
        result = await self.session.execute(
            select(FleetUser).order_by(FleetUser.created_at)
        )
        return list(result.scalars().all())

    async def get_by_email(self, email: str) -> FleetUser | None:
        """Look up by normalised email (callers pass the value from
        :func:`app.modules.fleet.schemas.normalise_email`)."""
        result = await self.session.execute(
            select(FleetUser).where(FleetUser.email == email)
        )
        return result.scalar_one_or_none()
