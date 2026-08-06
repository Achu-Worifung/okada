"""Data-access layer for riders (stub)."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select

from app.core.repository import BaseRepository
from app.modules.enums import UserRole
from app.modules.riders.models import Rider, RiderShift
from app.modules.users.models import User


class RiderRepository(BaseRepository[Rider]):
    model = Rider

    async def get_by_user(self, user_id: uuid.UUID) -> Rider | None:
        result = await self.session.execute(select(Rider).where(Rider.user_id == user_id))
        return result.scalar_one_or_none()

    async def list_online_settled(self, before: datetime) -> list[Rider]:
        """Riders flagged online whose row was last written before ``before``.

        The cutoff skips riders who *just* flipped themselves online, whose first
        heartbeat may not have landed yet — without it the presence reconciler
        could race a rider back offline the moment they came on.
        """
        result = await self.session.execute(
            select(Rider).where(Rider.is_online.is_(True), Rider.updated_at < before)
        )
        return list(result.scalars().all())

    async def list_inactive(self, cutoff: datetime) -> list[tuple[User, Rider]]:
        """Rider accounts that have gone dormant — candidates for the waitlist.

        A rider is dormant when they are currently offline, not already waitlisted
        or banned, and their last time online predates ``cutoff`` (falling back to
        sign-up for one who has never come online). Returns the ``(user, rider)``
        pair so the caller can waitlist the rider and free their region spot in one
        pass. Currently-online riders are excluded, so a rider on a long unbroken
        online stretch is never mistaken for dormant.
        """
        last_online = func.coalesce(Rider.last_online_at, Rider.created_at)
        result = await self.session.execute(
            select(User, Rider)
            .join(Rider, Rider.user_id == User.id)
            .where(
                User.role == UserRole.RIDER,
                User.is_banned.is_(False),
                Rider.waitlisted.is_(False),
                Rider.is_online.is_(False),
                last_online < cutoff,
            )
        )
        return [(user, rider) for user, rider in result.all()]

    async def lock_by_user(self, user_id: uuid.UUID) -> Rider | None:
        """Row-lock the rider until commit, serializing concurrent withdrawals.

        ``with_for_update`` is a no-op on SQLite (tests), where the single
        connection serializes anyway.
        """
        result = await self.session.execute(
            select(Rider).where(Rider.user_id == user_id).with_for_update()
        )
        return result.scalar_one_or_none()


class RiderShiftRepository(BaseRepository[RiderShift]):
    model = RiderShift

    async def active_for_user(self, user_id: uuid.UUID) -> RiderShift | None:
        """The rider's currently-open shift (clocked in, not yet out), if any."""
        result = await self.session.execute(
            select(RiderShift).where(
                RiderShift.user_id == user_id, RiderShift.ended_at.is_(None)
            )
        )
        return result.scalar_one_or_none()

    async def list_for_user(
        self, user_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[RiderShift]:
        result = await self.session.execute(
            select(RiderShift)
            .where(RiderShift.user_id == user_id)
            .order_by(RiderShift.started_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def total_earnings(self, user_id: uuid.UUID) -> float:
        """Sum of wages over the rider's completed (closed) shifts."""
        result = await self.session.execute(
            select(func.coalesce(func.sum(RiderShift.earnings), 0.0)).where(
                RiderShift.user_id == user_id, RiderShift.ended_at.is_not(None)
            )
        )
        return float(result.scalar_one())

    async def completed_since(
        self, user_id: uuid.UUID, since: datetime
    ) -> list[RiderShift]:
        """Closed shifts the rider started on/after ``since``.

        Durations are summed in Python (dialect-agnostic — no interval maths in
        SQL) to measure how long they've been on shift in a recent window."""
        result = await self.session.execute(
            select(RiderShift).where(
                RiderShift.user_id == user_id,
                RiderShift.ended_at.is_not(None),
                RiderShift.started_at >= since,
            )
        )
        return list(result.scalars().all())
