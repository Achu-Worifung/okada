"""Rider business logic — profile, availability, service region and pay mode."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.core.config import Settings
from app.core.exceptions import ConflictError
from app.modules.enums import RiderPayMode
from app.modules.riders.models import Rider, RiderShift
from app.modules.riders.repository import RiderRepository, RiderShiftRepository
from app.modules.riders.schemas import RiderOnlineUpdate


def launch_pay_defaults(settings: Settings) -> tuple[RiderPayMode, float | None]:
    """The pay mode (and rate) a brand-new rider onboards with.

    During launch that's a flat hourly wage; otherwise the standard
    per-delivery model. Kept in one place so every rider-creation path agrees.
    """
    if settings.launch_hourly_pay:
        return RiderPayMode.HOURLY, settings.launch_hourly_rate
    return RiderPayMode.PER_DELIVERY, None


def new_rider(
    user_id: uuid.UUID, settings: Settings, *, region_id: uuid.UUID | None = None
) -> Rider:
    """A fresh Rider row with the launch-appropriate pay mode applied."""
    pay_mode, hourly_rate = launch_pay_defaults(settings)
    return Rider(
        user_id=user_id,
        region_id=region_id,
        pay_mode=pay_mode,
        hourly_rate=hourly_rate,
    )


class RiderService:
    def __init__(self, repository: RiderRepository, settings: Settings) -> None:
        self._repository = repository
        self._settings = settings

    async def get_or_create(self, user_id: uuid.UUID) -> Rider:
        rider = await self._repository.get_by_user(user_id)
        if rider is None:
            rider = await self._repository.add(new_rider(user_id, self._settings))
        return rider

    async def set_online(self, user_id: uuid.UUID, payload: RiderOnlineUpdate) -> Rider:
        rider = await self.get_or_create(user_id)
        rider.is_online = payload.is_online
        if payload.current_lat is not None:
            rider.current_lat = payload.current_lat
        if payload.current_lng is not None:
            rider.current_lng = payload.current_lng
        return rider


def _aware(dt: datetime) -> datetime:
    """Treat a naive timestamp (SQLite round-trips lose tz) as UTC."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


class ShiftService:
    """Hourly-shift clock-in/out for launch riders.

    Only hourly-paid riders keep shifts; a per-delivery rider is paid per fare
    and has nothing to clock. Wages are frozen at clock-out from the elapsed
    time and the rate captured at clock-in.
    """

    def __init__(
        self,
        shifts: RiderShiftRepository,
        riders: RiderRepository,
        settings: Settings,
    ) -> None:
        self._shifts = shifts
        self._riders = riders
        self._settings = settings

    async def clock_in(self, user_id: uuid.UUID) -> RiderShift:
        rider = await self._riders.get_by_user(user_id)
        if rider is None or rider.pay_mode is not RiderPayMode.HOURLY:
            raise ConflictError("Shifts are only for hourly-paid riders.")
        if await self._shifts.active_for_user(user_id) is not None:
            raise ConflictError("You are already clocked in.")
        rate = rider.hourly_rate
        if rate is None:
            rate = self._settings.launch_hourly_rate
        return await self._shifts.add(
            RiderShift(
                user_id=user_id,
                started_at=datetime.now(UTC),
                hourly_rate=rate,
            )
        )

    async def clock_out(self, user_id: uuid.UUID) -> RiderShift:
        shift = await self._shifts.active_for_user(user_id)
        if shift is None:
            raise ConflictError("You are not clocked in.")
        ended = datetime.now(UTC)
        hours = max((ended - _aware(shift.started_at)).total_seconds() / 3600, 0.0)
        shift.ended_at = ended
        shift.earnings = round(hours * shift.hourly_rate, 2)
        await self._shifts.session.flush()
        return shift

    async def active(self, user_id: uuid.UUID) -> RiderShift | None:
        return await self._shifts.active_for_user(user_id)

    async def list_for_user(
        self, user_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[RiderShift]:
        return await self._shifts.list_for_user(user_id, limit=limit, offset=offset)
