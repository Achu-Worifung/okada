"""Region business logic — listing, admin management, and rider assignment.

Owns the one rule that matters operationally: a region only takes so many
riders. Assignment counts the region's current riders against its effective cap
(its own override, or the platform default) and refuses once it's full.
"""
from __future__ import annotations

import uuid

from app.core.config import Settings
from app.core.exceptions import ConflictError, NotFoundError
from app.modules.regions.models import Region
from app.modules.regions.repository import RegionRepository
from app.modules.regions.schemas import (
    AdminRegionRead,
    RegionCreate,
    RegionRead,
    RegionUpdate,
)
from app.modules.riders.models import Rider
from app.modules.riders.repository import RiderRepository
from app.modules.riders.service import new_rider


class RegionService:
    def __init__(
        self,
        regions: RegionRepository,
        riders: RiderRepository,
        settings: Settings,
    ) -> None:
        self._regions = regions
        self._riders = riders
        self._settings = settings
        self._default_cap = settings.default_region_rider_cap

    def _effective_cap(self, region: Region) -> int:
        return region.rider_cap if region.rider_cap is not None else self._default_cap

    def _read(self, region: Region, count: int) -> RegionRead:
        cap = self._effective_cap(region)
        return RegionRead(
            id=region.id,
            name=region.name,
            slug=region.slug,
            is_active=region.is_active,
            rider_cap=cap,
            rider_count=count,
            accepting_riders=region.is_active and count < cap,
        )

    # --- Reads ------------------------------------------------------------

    async def list_regions(self, *, active_only: bool) -> list[RegionRead]:
        regions = await self._regions.list_all(active_only=active_only)
        counts = await self._regions.rider_counts()
        return [self._read(r, counts.get(r.id, 0)) for r in regions]

    async def list_admin(self) -> list[AdminRegionRead]:
        regions = await self._regions.list_all(active_only=False)
        counts = await self._regions.rider_counts()
        out: list[AdminRegionRead] = []
        for r in regions:
            base = self._read(r, counts.get(r.id, 0))
            out.append(
                AdminRegionRead(
                    **base.model_dump(),
                    rider_cap_override=r.rider_cap,
                    created_at=r.created_at,
                )
            )
        return out

    async def get(self, region_id: uuid.UUID) -> Region:
        region = await self._regions.get(region_id)
        if region is None:
            raise NotFoundError("Region not found.")
        return region

    # --- Admin management -------------------------------------------------

    async def create(self, payload: RegionCreate) -> Region:
        if await self._regions.get_by_slug(payload.slug) is not None:
            raise ConflictError("A region with this slug already exists.")
        return await self._regions.add(
            Region(
                name=payload.name,
                slug=payload.slug,
                rider_cap=payload.rider_cap,
                is_active=payload.is_active,
            )
        )

    async def update(self, region_id: uuid.UUID, payload: RegionUpdate) -> Region:
        region = await self.get(region_id)
        data = payload.model_dump(exclude_unset=True)
        if "name" in data:
            region.name = data["name"]
        if "rider_cap" in data:
            region.rider_cap = data["rider_cap"]
        if "is_active" in data:
            region.is_active = data["is_active"]
        await self._regions.session.flush()
        return region

    # --- Rider assignment -------------------------------------------------

    async def assign_rider(self, user_id: uuid.UUID, region_id: uuid.UUID) -> Rider:
        """Put a rider in a region, enforcing the region's rider cap.

        Idempotent for a rider already in the region (no-op, never counts them
        against the cap twice). Switching regions frees a slot in the old one.
        This is also how a waitlisted rider comes back: taking an open spot here
        clears their waitlist flag, so a returning rider re-queues through the
        same cap check as anyone else (and picks another region if theirs is now
        full).
        """
        region = await self.get(region_id)
        if not region.is_active:
            raise ConflictError("This region isn't accepting riders right now.")

        rider = await self._riders.get_by_user(user_id)
        if rider is not None and rider.region_id == region_id and not rider.waitlisted:
            return rider  # already here

        count = await self._regions.rider_count(region_id)
        if count >= self._effective_cap(region):
            raise ConflictError(
                "This region has reached its rider limit. Please choose another.",
                details={"region_id": str(region_id), "rider_cap": self._effective_cap(region)},
            )

        if rider is None:
            rider = await self._riders.add(new_rider(user_id, region_id=region_id))
        else:
            rider.region_id = region_id
            self._clear_waitlist(rider)
            await self._riders.session.flush()
        return rider

    async def restore_from_waitlist(self, user_id: uuid.UUID) -> Rider | None:
        """Give a returning waitlisted rider their old spot back, if it's free.

        A no-op that just returns the rider when they aren't waitlisted. When they
        are, this tries to re-claim the region they held before going quiet: if
        that region is still active and under its cap, they're restored into it
        and taken off the waitlist. If the remembered region is gone or has filled
        up in the meantime, it raises so the caller can steer them to pick another
        (via :meth:`assign_rider`) rather than silently leaving them stranded.
        """
        rider = await self._riders.get_by_user(user_id)
        if rider is None or not rider.waitlisted:
            return rider

        remembered = rider.waitlisted_region_id
        region = await self._regions.get(remembered) if remembered else None
        if region is None or not region.is_active:
            raise ConflictError(
                "Your old region isn't available anymore — choose a region to "
                "start riding again.",
                details={"reason": "waitlisted"},
            )
        count = await self._regions.rider_count(region.id)
        if count >= self._effective_cap(region):
            raise ConflictError(
                "Your region filled up while you were away — choose another to "
                "start riding again.",
                details={"reason": "region_full", "region_id": str(region.id)},
            )
        rider.region_id = region.id
        self._clear_waitlist(rider)
        await self._riders.session.flush()
        return rider

    @staticmethod
    def _clear_waitlist(rider: Rider) -> None:
        """Take a rider off the waitlist once they hold a region again."""
        rider.waitlisted = False
        rider.waitlisted_at = None
        rider.waitlisted_region_id = None
