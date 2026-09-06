"""What is going wrong right now.

The console's job is not to list everything — a dispatcher who wanted a list
already has one. It is to show the jobs that need a human, which is a much
smaller set and the only one worth putting at the top of a screen.

Four buckets, each named for what the dispatcher would do about it:

* **unassigned** — nobody has taken it and the dispatch loop has had its chance.
  Someone has to be phoned.
* **late** — it was promised for a time that has passed.
* **stuck** — a rider holds it but nothing has happened for a while. Usually a
  dead phone, a flat battery or a breakdown; always worth a call.
* **failed** — cancelled or expired recently, so it is still someone's problem
  even though the system has stopped trying.

They deliberately overlap. A job can be both late and stuck, and hiding it from
one list because it appears in another is how something gets missed.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.repository import ACTIVE_STATUSES
from app.modules.admin.schemas import AdminDeliveryRead
from app.modules.admin.service import AdminService
from app.modules.deliveries.models import Delivery, DeliveryEvent
from app.modules.enums import DeliveryStatus

#: A PENDING job older than this has outlived the dispatch loop's own attempts.
UNASSIGNED_AFTER = timedelta(minutes=10)

#: An active job whose last event is older than this has gone quiet.
STUCK_AFTER = timedelta(minutes=45)

#: How far back a finished-badly job stays worth looking at.
FAILED_WITHIN = timedelta(hours=24)

_LIMIT = 100


class JobExceptions(BaseModel):
    """The four buckets, plus a count so a badge can be drawn without summing."""

    unassigned: list[AdminDeliveryRead]
    late: list[AdminDeliveryRead]
    stuck: list[AdminDeliveryRead]
    failed: list[AdminDeliveryRead]
    total: int


class JobExceptionService:
    def __init__(self, session: AsyncSession, admin: AdminService) -> None:
        self._session = session
        self._admin = admin

    async def read(self) -> JobExceptions:
        now = datetime.now(UTC)
        unassigned = await self._ids(
            select(Delivery.id).where(
                Delivery.status == DeliveryStatus.PENDING,
                Delivery.created_at < now - UNASSIGNED_AFTER,
            )
        )
        late = await self._ids(
            select(Delivery.id).where(
                Delivery.status.in_((DeliveryStatus.PENDING, *ACTIVE_STATUSES)),
                Delivery.scheduled_at.is_not(None),
                Delivery.scheduled_at < now,
            )
        )
        # The last event on each active job. A job whose most recent event is old
        # is one nothing has happened to, which is not the same as an old job —
        # a long delivery that is still reporting is fine.
        last_event = (
            select(
                DeliveryEvent.delivery_id.label("delivery_id"),
                func.max(DeliveryEvent.created_at).label("last_at"),
            )
            .group_by(DeliveryEvent.delivery_id)
            .subquery()
        )
        stuck = await self._ids(
            select(Delivery.id)
            .join(last_event, last_event.c.delivery_id == Delivery.id)
            .where(
                Delivery.status.in_(ACTIVE_STATUSES),
                last_event.c.last_at < now - STUCK_AFTER,
            )
        )
        failed = await self._ids(
            select(Delivery.id).where(
                Delivery.status.in_(
                    (DeliveryStatus.CANCELLED, DeliveryStatus.EXPIRED)
                ),
                Delivery.created_at > now - FAILED_WITHIN,
            )
        )

        rows = await self._rows(unassigned | late | stuck | failed)
        buckets = JobExceptions(
            unassigned=[rows[i] for i in unassigned if i in rows],
            late=[rows[i] for i in late if i in rows],
            stuck=[rows[i] for i in stuck if i in rows],
            failed=[rows[i] for i in failed if i in rows],
            # Distinct jobs, not the sum of the buckets: a job that is both late
            # and stuck is one thing to deal with, and a badge that counted it
            # twice would overstate the morning.
            total=len(rows),
        )
        return buckets

    async def _ids(self, stmt) -> set:  # noqa: ANN001 - a Select of Delivery.id
        rows = await self._session.execute(stmt.limit(_LIMIT))
        return set(rows.scalars().all())

    async def _rows(self, ids: set) -> dict:
        """Render each job once, through the same view the jobs list uses.

        Reused rather than re-shaped so a job looks identical wherever the
        console shows it — a dispatcher comparing the exceptions strip with the
        job list should not have to work out that they are the same record.
        """
        if not ids:
            return {}
        page = await self._admin.list_deliveries(
            status=None, query=None, limit=len(ids) * 4, offset=0
        )
        return {job.id: job for job in page.items if job.id in ids}
