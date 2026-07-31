"""Data access for developer accounts."""
from __future__ import annotations

from sqlalchemy import select

from app.core.repository import BaseRepository
from app.modules.developers.models import DeveloperAccount


class DeveloperAccountRepository(BaseRepository[DeveloperAccount]):
    model = DeveloperAccount

    async def get_by_email(self, email: str) -> DeveloperAccount | None:
        """Look up by normalised email (callers pass the value from
        :func:`app.modules.developers.schemas.normalise_email`)."""
        result = await self.session.execute(
            select(DeveloperAccount).where(DeveloperAccount.email == email)
        )
        return result.scalar_one_or_none()
