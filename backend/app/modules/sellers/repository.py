"""Data access for seller accounts."""
from __future__ import annotations

from sqlalchemy import select

from app.core.repository import BaseRepository
from app.modules.sellers.models import SellerAccount


class SellerAccountRepository(BaseRepository[SellerAccount]):
    model = SellerAccount

    async def get_by_email(self, email: str) -> SellerAccount | None:
        """Look up by normalised email (callers pass the value from
        :func:`app.modules.sellers.schemas.normalise_email`)."""
        result = await self.session.execute(
            select(SellerAccount).where(SellerAccount.email == email)
        )
        return result.scalar_one_or_none()
