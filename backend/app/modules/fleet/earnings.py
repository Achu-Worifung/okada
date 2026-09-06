"""What each rider earned, and whether the fleet has paid them.

The report that replaced ``payouts``. The distinction is the whole pivot in one
table: ``payouts`` moved money out of our Paystack balance to a rider, which made
us the employer in everything but name. This moves nothing. It totals the shifts
a rider worked in a window and lets the fleet mark them settled on its own
ledger, after paying them however it already pays people.

CSV as well as JSON, because the fleet's accountant does not use our console —
they use a spreadsheet, and an export they can open is worth more than a screen
they have to retype.
"""
from __future__ import annotations

import csv
import io
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.modules.deliveries.models import Delivery
from app.modules.enums import DeliveryStatus, UserRole
from app.modules.riders.models import RiderShift
from app.modules.users.models import User


class RiderEarnings(BaseModel):
    """One rider's line in the report."""

    user_id: uuid.UUID
    name: str | None
    phone: str
    #: Closed shifts in the window, and the hours they add up to.
    shifts: int
    hours: float
    #: Wages from shifts, at the rate frozen when each was worked.
    shift_earnings: float
    #: Deliveries completed in the window. Not money — the fleet may pay per
    #: delivery, per hour, or neither — but it is the number they check the
    #: wage against, so leaving it out would mean exporting twice.
    deliveries: int
    #: Shifts in the window nobody has marked paid yet.
    unpaid_shifts: int
    unpaid_earnings: float


class EarningsReport(BaseModel):
    from_date: date
    to_date: date
    riders: list[RiderEarnings]
    total_earnings: float
    total_unpaid: float


def _window(from_date: date, to_date: date) -> tuple[datetime, datetime]:
    """Inclusive of both days, in UTC.

    A fleet asking for "1st to 7th" means the whole of the 7th. Ending the
    window at midnight *starting* the 7th would silently drop a day's wages,
    which is the kind of bug that gets found by a rider, not by us.
    """
    return (
        datetime.combine(from_date, time.min, tzinfo=UTC),
        datetime.combine(to_date, time.max, tzinfo=UTC),
    )


@dataclass(slots=True)
class _Totals:
    """One rider's running totals while the report is being assembled."""

    shifts: int = 0
    hours: float = 0.0
    earnings: float = 0.0
    unpaid_shifts: int = 0
    unpaid_earnings: float = 0.0


def _hours(shift: RiderShift) -> float:
    """A closed shift's length. Naive-safe, because SQLite hands back naive
    datetimes where PostgreSQL hands back aware ones and subtracting the two
    raises — the same guard used across this codebase."""
    started, ended = shift.started_at, shift.ended_at
    if ended is None:
        return 0.0
    if started.tzinfo is None:
        started = started.replace(tzinfo=UTC)
    if ended.tzinfo is None:
        ended = ended.replace(tzinfo=UTC)
    return max(0.0, (ended - started).total_seconds() / 3600.0)


class EarningsService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def report(self, from_date: date, to_date: date) -> EarningsReport:
        start, end = _window(from_date, to_date)

        # Closed shifts only: an open shift has no frozen wage yet
        # (``earnings`` is 0 until clock-out), so including it would report a
        # rider as having worked for nothing.
        #
        # Aggregated in Python rather than SQL because the one interesting sum —
        # hours — is a datetime difference, and SQLite and PostgreSQL spell that
        # differently enough that the query would need a dialect branch the test
        # suite could only exercise one side of. A fleet's month of shifts is
        # thousands of rows, not millions.
        found = await self._session.execute(
            select(RiderShift).where(
                RiderShift.ended_at.is_not(None),
                RiderShift.ended_at >= start,
                RiderShift.ended_at <= end,
            )
        )
        totals: dict[uuid.UUID, _Totals] = {}
        for shift in found.scalars().all():
            line = totals.setdefault(shift.user_id, _Totals())
            line.shifts += 1
            line.earnings += shift.earnings
            line.hours += _hours(shift)
            if shift.paid_at is None:
                line.unpaid_shifts += 1
                line.unpaid_earnings += shift.earnings

        delivery_rows = await self._session.execute(
            select(Delivery.rider_id, func.count(Delivery.id))
            .where(
                Delivery.rider_id.is_not(None),
                Delivery.status == DeliveryStatus.DELIVERED,
                Delivery.delivered_at >= start,
                Delivery.delivered_at <= end,
            )
            .group_by(Delivery.rider_id)
        )
        completed = {rider_id: int(count) for rider_id, count in delivery_rows.all()}

        # Every rider on the roster, not only those with rows in the window: a
        # rider who worked nothing this month is a fact the fleet wants to see,
        # and a report that silently omits people is one nobody trusts.
        riders = await self._session.execute(
            select(User).where(User.role == UserRole.RIDER).order_by(User.name)
        )
        lines = []
        for user in riders.scalars().all():
            line = totals.get(user.id, _Totals())
            lines.append(
                RiderEarnings(
                    user_id=user.id,
                    name=user.name,
                    phone=user.phone,
                    shifts=line.shifts,
                    hours=round(line.hours, 2),
                    shift_earnings=round(line.earnings, 2),
                    deliveries=completed.get(user.id, 0),
                    unpaid_shifts=line.unpaid_shifts,
                    unpaid_earnings=round(line.unpaid_earnings, 2),
                )
            )
        return EarningsReport(
            from_date=from_date,
            to_date=to_date,
            riders=lines,
            total_earnings=round(sum(r.shift_earnings for r in lines), 2),
            total_unpaid=round(sum(r.unpaid_earnings for r in lines), 2),
        )

    async def mark_paid(
        self, user_id: uuid.UUID, from_date: date, to_date: date
    ) -> int:
        """Record that this rider's shifts in the window have been settled.

        Returns how many shifts were marked. Already-marked shifts are left
        alone rather than re-stamped, so running it twice does not rewrite the
        date the fleet actually paid.
        """
        rider = await self._session.get(User, user_id)
        if rider is None or rider.role is not UserRole.RIDER:
            raise NotFoundError("Rider not found.")

        start, end = _window(from_date, to_date)
        found = await self._session.execute(
            select(RiderShift).where(
                RiderShift.user_id == user_id,
                RiderShift.ended_at.is_not(None),
                RiderShift.ended_at >= start,
                RiderShift.ended_at <= end,
                RiderShift.paid_at.is_(None),
            )
        )
        now = datetime.now(UTC)
        rows = list(found.scalars().all())
        for shift in rows:
            shift.paid_at = now
        return len(rows)


def to_csv(report: EarningsReport) -> str:
    """The same report, in the form the fleet's accountant already works in."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "rider",
            "phone",
            "shifts",
            "hours",
            "shift_earnings_ghs",
            "deliveries",
            "unpaid_shifts",
            "unpaid_earnings_ghs",
        ]
    )
    for line in report.riders:
        writer.writerow(
            [
                line.name or "",
                line.phone,
                line.shifts,
                f"{line.hours:.2f}",
                f"{line.shift_earnings:.2f}",
                line.deliveries,
                line.unpaid_shifts,
                f"{line.unpaid_earnings:.2f}",
            ]
        )
    return buffer.getvalue()
