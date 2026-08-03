"""Data access for regions (and rider counts per region)."""
from __future__ import annotations

import uuid

from sqlalchemy import func, select

from app.core.repository import BaseRepository
from app.modules.regions.models import Region
from app.modules.riders.models import Rider


class RegionRepository(BaseRepository[Region]):
    model = Region

    async def get_by_slug(self, slug: str) -> Region | None:
        result = await self.session.execute(
            select(Region).where(Region.slug == slug)
        )
        return result.scalar_one_or_none()

    async def list_all(self, *, active_only: bool) -> list[Region]:
        stmt = select(Region).order_by(Region.name)
        if active_only:
            stmt = stmt.where(Region.is_active.is_(True))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def rider_count(self, region_id: uuid.UUID) -> int:
        """How many riders are currently assigned to a region."""
        result = await self.session.execute(
            select(func.count(Rider.id)).where(Rider.region_id == region_id)
        )
        return int(result.scalar_one())

    async def rider_counts(self) -> dict[uuid.UUID, int]:
        """Rider count keyed by region id, for listing every region at once."""
        result = await self.session.execute(
            select(Rider.region_id, func.count(Rider.id))
            .where(Rider.region_id.is_not(None))
            .group_by(Rider.region_id)
        )
        return {region_id: int(count) for region_id, count in result.all()}
