"""The live board: where every rider is, and every job still in play.

The one endpoint in the console that cannot be assembled from an existing
service, because it is the one question nobody has asked this system before.
``modules/admin`` answers "list the deliveries" and ``RiderLocationStore.nearby``
answers "who is close to this pickup" — the board asks neither. It asks *show me
my operation*, which means joining two stores that know nothing about each other:
live positions in Redis, and jobs in Postgres.

Both halves are already tenant-scoped — ``geo_key()`` carries the tenant in the
key and every Postgres query is filtered by the request's tenant — so this file
adds no isolation of its own, and deliberately so. A join is the wrong place to
be the last line of defence.
"""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.repository import OPEN_STATUSES
from app.modules.admin.service import AdminService
from app.modules.enums import DeliveryStatus
from app.modules.fleet.schemas import BoardRead, BoardRider
from app.modules.riders.location_store import RiderLocationStore
from app.modules.riders.models import Rider
from app.modules.users.models import User

#: A board is a screen, not a report. Past a few hundred open jobs a dispatcher
#: is not reading them anyway, and the exceptions view is the right tool.
MAX_BOARD_JOBS = 300


class BoardService:
    def __init__(
        self,
        session: AsyncSession,
        admin: AdminService,
        locations: RiderLocationStore | None,
    ) -> None:
        self._session = session
        self._admin = admin
        self._locations = locations

    async def read(self) -> BoardRead:
        jobs = await self._admin.list_deliveries(
            status=OPEN_STATUSES, query=None, limit=MAX_BOARD_JOBS, offset=0
        )
        if self._locations is None:
            # No Redis: the jobs are still entirely correct, and saying "no live
            # positions" is a better answer than an empty map that reads as
            # "every rider is offline".
            return BoardRead(riders=[], jobs=jobs.items, live_positions=False)

        positions = await self._locations.all_positions()
        if not positions:
            return BoardRead(riders=[], jobs=jobs.items)

        by_user = {p.user_id: p for p in positions}
        details = await self._rider_details(list(by_user))
        # Which rider is on which job comes from the job list we already have,
        # rather than a query per rider: the board's jobs *are* the open ones, so
        # a rider carrying work is by definition named in it.
        carrying = {
            j.rider_id: j.id
            for j in jobs.items
            if j.rider_id is not None and j.status is not DeliveryStatus.PENDING
        }
        riders = [
            BoardRider(
                user_id=user_id,
                lat=position.lat,
                lng=position.lng,
                delivery_id=carrying.get(user_id),
                **details.get(user_id, {}),
            )
            for user_id, position in by_user.items()
        ]
        # Idle riders first: the dispatcher's eye should land on the capacity
        # they can spend, not on the riders already busy.
        riders.sort(key=lambda r: (r.delivery_id is not None, r.name or ""))
        return BoardRead(riders=riders, jobs=jobs.items)

    async def _rider_details(
        self, user_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, dict[str, str | None]]:
        """Names, numbers and vehicles for the riders currently on the map.

        One query for all of them. A dot the dispatcher cannot phone is not much
        use, and per-rider lookups over sixty riders is the kind of thing that
        makes a live screen feel slow.
        """
        if not user_ids:
            return {}
        rows = await self._session.execute(
            select(User, Rider)
            .join(Rider, Rider.user_id == User.id, isouter=True)
            .where(User.id.in_(user_ids))
        )
        return {
            user.id: {
                "name": user.name,
                "phone": user.phone,
                "vehicle": rider.vehicle if rider is not None else None,
            }
            for user, rider in rows.all()
        }

