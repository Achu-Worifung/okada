"""Rider business logic — profile, availability, service region and shifts."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.core.exceptions import ConflictError, ForbiddenError
from app.modules.billing.entitlements import check_rider_capacity
from app.modules.riders.models import Rider, RiderShift
from app.modules.riders.repository import RiderRepository, RiderShiftRepository
from app.modules.riders.schemas import RiderOnlineUpdate
from app.modules.tenant_settings.service import TenantSettingsService


def new_rider(user_id: uuid.UUID, *, region_id: uuid.UUID | None = None) -> Rider:
    """A fresh Rider row. Whether they're paid hourly is a platform-wide launch
    setting, not stored per rider — so nothing pay-related is set here."""
    return Rider(user_id=user_id, region_id=region_id)


class RiderService:
    def __init__(self, repository: RiderRepository) -> None:
        self._repository = repository

    async def get_or_create(self, user_id: uuid.UUID) -> Rider:
        rider = await self._repository.get_by_user(user_id)
        if rider is None:
            # The plan's rider cap is checked here — where a rider *joins* —
            # and nowhere else. An existing rider takes the branch above and is
            # never affected, so a billing limit can never strand somebody
            # mid-shift; the refusal reaches an owner onboarding a new rider.
            await check_rider_capacity(self._repository.session)
            rider = await self._repository.add(new_rider(user_id))
        return rider

    async def set_online(self, user_id: uuid.UUID, payload: RiderOnlineUpdate) -> Rider:
        rider = await self.get_or_create(user_id)
        # A waitlisted rider gave up their region spot after going quiet; they
        # can't come back online until they re-join a region (which clears the
        # flag). Going offline is always allowed, so this only gates coming on.
        if payload.is_online and rider.waitlisted:
            raise ForbiddenError(
                "You're on the waitlist. Re-join a region in the app to start "
                "riding again.",
                details={"reason": "waitlisted"},
            )
        was_online = rider.is_online
        rider.is_online = payload.is_online
        # Refresh the "last seen working" clock the dormant-rider sweep reads:
        # when they come online, and when an online session ends. A redundant
        # offline ping (already offline) is left alone so it can't masquerade as
        # activity. Heartbeats deliberately don't write here — only Redis presence.
        if payload.is_online or was_online:
            rider.last_online_at = datetime.now(UTC)
        if payload.current_lat is not None:
            rider.current_lat = payload.current_lat
        if payload.current_lng is not None:
            rider.current_lng = payload.current_lng
        return rider


def _aware(dt: datetime) -> datetime:
    """Treat a naive timestamp (SQLite round-trips lose tz) as UTC."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _hours_label(hours: float) -> str:
    """A tidy '8-hour' / '8.5-hour' label for user-facing messages."""
    text = str(int(hours)) if hours == int(hours) else str(hours)
    return f"{text}-hour"


async def worked_seconds_recently(
    shifts: RiderShiftRepository, user_id: uuid.UUID
) -> float:
    """Seconds the rider has spent on completed shifts in the last 24 hours.

    Shared by the shift, online and dispatch paths so they all measure fatigue
    against the same rolling window."""
    since = datetime.now(UTC) - timedelta(hours=24)
    recent = await shifts.completed_since(user_id, since)
    return sum(
        max((_aware(s.ended_at) - _aware(s.started_at)).total_seconds(), 0.0)
        for s in recent
        if s.ended_at is not None
    )


async def is_over_hour_limit(
    shifts: RiderShiftRepository, user_id: uuid.UUID, settings: Settings
) -> bool:
    """Whether the rider has hit their fatigue cap in the last 24 hours.

    False when the cap is disabled, and for any rider with no recent shifts —
    so per-delivery riders (who don't clock shifts) are never affected."""
    cap_s = settings.max_shift_hours * 3600
    if not cap_s:
        return False
    return await worked_seconds_recently(shifts, user_id) >= cap_s


class ShiftService:
    """Hourly-shift clock-in/out, gated on the platform launch incentive.

    Riders can clock shifts only while the launch hourly-pay switch is on (the
    guarantee that pays them for time available when there aren't deliveries to
    take). Wages are frozen at clock-out from the elapsed time and the platform
    rate captured at clock-in.

    A fatigue cap (``max_shift_hours``) limits how long a rider may be on shift
    within any rolling 24 hours: they can't clock in once they've hit it, and a
    shift's wages never exceed the hours still left in that allowance — so no one
    can work (or bill) a straight 8-hour stretch and immediately start another.
    """

    def __init__(
        self,
        shifts: RiderShiftRepository,
        riders: RiderRepository,
        settings: Settings,
        platform: TenantSettingsService,
    ) -> None:
        self._shifts = shifts
        self._riders = riders
        self._settings = settings
        self._platform = platform

    async def at_daily_limit(self, user_id: uuid.UUID) -> bool:
        """Whether the rider has hit their fatigue cap in the last 24 hours."""
        return await is_over_hour_limit(self._shifts, user_id, self._settings)

    async def clock_in(self, user_id: uuid.UUID) -> RiderShift:
        platform = await self._platform.get()
        if not platform.hourly_pay_enabled:
            raise ConflictError(
                "Hourly pay isn't active right now — you're paid per delivery.",
                details={"reason": "hourly_pay_disabled"},
            )
        if await self._riders.get_by_user(user_id) is None:
            raise ConflictError("Only riders can clock in for a shift.")
        if await self._shifts.active_for_user(user_id) is not None:
            raise ConflictError("You are already clocked in.")
        if await self.at_daily_limit(user_id):
            raise ConflictError(
                f"You've reached your {_hours_label(self._settings.max_shift_hours)} "
                "limit for the day. Take a break — you can clock in again later.",
                details={"max_shift_hours": self._settings.max_shift_hours},
            )
        return await self._shifts.add(
            RiderShift(
                user_id=user_id,
                started_at=datetime.now(UTC),
                hourly_rate=platform.hourly_rate,
            )
        )

    async def clock_out(self, user_id: uuid.UUID) -> RiderShift:
        shift = await self._shifts.active_for_user(user_id)
        if shift is None:
            raise ConflictError("You are not clocked in.")
        ended = datetime.now(UTC)
        elapsed = max((ended - _aware(shift.started_at)).total_seconds(), 0.0)
        # Pay only up to what's left of the 24h allowance, so the day's wages
        # never exceed the cap even across back-to-back shifts.
        cap_s = self._settings.max_shift_hours * 3600
        if cap_s:
            worked = await worked_seconds_recently(self._shifts, user_id)
            allowance = max(cap_s - worked, 0.0)
            paid = min(elapsed, allowance)
        else:
            paid = elapsed
        shift.ended_at = ended
        shift.earnings = round(paid / 3600 * shift.hourly_rate, 2)
        await self._shifts.session.flush()
        return shift

    def must_end_by(self, shift: RiderShift) -> datetime | None:
        """When an open shift hits the single-stretch cap and should auto-end.

        None for a closed shift or when the cap is disabled — the app polls this
        to clock a rider out at the limit rather than let a shift run forever."""
        if shift.ended_at is not None or not self._settings.max_shift_hours:
            return None
        return _aware(shift.started_at) + timedelta(hours=self._settings.max_shift_hours)

    async def active(self, user_id: uuid.UUID) -> RiderShift | None:
        return await self._shifts.active_for_user(user_id)

    async def list_for_user(
        self, user_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[RiderShift]:
        return await self._shifts.list_for_user(user_id, limit=limit, offset=offset)
