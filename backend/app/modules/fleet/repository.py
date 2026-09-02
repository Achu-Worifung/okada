"""Data access for developer accounts."""
from __future__ import annotations

from sqlalchemy import select

from app.core.repository import BaseRepository
from app.modules.fleet.models import FleetUser


class FleetUserRepository(BaseRepository[FleetUser]):
    model = FleetUser

    async def get_by_email(self, email: str) -> FleetUser | None:
        """Look up by normalised email (callers pass the value from
        :func:`app.modules.fleet.schemas.normalise_email`)."""
        result = await self.session.execute(
            select(FleetUser).where(FleetUser.email == email)
        )
        return result.scalar_one_or_none()
