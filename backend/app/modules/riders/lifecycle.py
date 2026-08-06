"""Dormant-rider cleanup — kick out riders who stopped coming online.

A rider who hasn't come online for a long time is not a rider the platform can
dispatch, but their account lingers: it still counts toward a region's rider cap,
still shows on the admin roster, and still carries whatever access a working rider
has. The nightly sweep here deactivates those accounts so the working pool stays
made of riders who actually turn up.

"Deactivate" reuses the moderation ban gate rather than inventing a second
suspended state — a banned rider already can't go online, accept offers, or be
dispatched, which is exactly what "kicked out" means. The moderation log records
it with its own ``deactivate`` action and a ``system`` actor, so an operator can
tell an automatic dormancy cleanup from a ban handed down for misconduct, and a
returning rider is restored with an ordinary unban from the admin console.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.core.logging import get_logger
from app.modules.notifications.base import Notifier, NullNotifier
from app.modules.riders.models import RiderModerationEvent
from app.modules.riders.repository import RiderRepository

logger = get_logger(__name__)

# Written into the moderation log and the account's ban reason so the cause is
# legible wherever the record surfaces later.
_MODERATION_ACTION = "deactivate"
_SYSTEM_ACTOR = "system"


class InactiveRiderService:
    """Deactivate riders who have gone dormant, driven by a nightly Celery beat."""

    def __init__(
        self,
        riders: RiderRepository,
        settings: Settings,
        notifier: Notifier | None = None,
    ) -> None:
        self._riders = riders
        self._settings = settings
        self._notifier = notifier or NullNotifier()

    async def deactivate_inactive(self, *, now: datetime | None = None) -> int:
        """Suspend every rider whose last time online predates the inactivity
        window, and return how many were deactivated.

        A no-op (returns 0) when the window is set to 0, which disables the sweep.
        Idempotent: a deactivated rider is banned, so the next sweep skips them.
        """
        max_days = self._settings.inactive_rider_max_days
        if not max_days:
            return 0
        now = now or datetime.now(UTC)
        cutoff = now - timedelta(days=max_days)
        dormant = await self._riders.list_inactive(cutoff)
        reason = f"Deactivated after {max_days} days without coming online."
        for user, rider in dormant:
            user.is_banned = True
            user.ban_reason = reason
            user.banned_at = now
            rider.is_online = False
            self._riders.session.add(
                RiderModerationEvent(
                    user_id=user.id,
                    action=_MODERATION_ACTION,
                    reason=reason,
                    actor=_SYSTEM_ACTOR,
                )
            )
        await self._riders.session.flush()
        # Best-effort heads-up so a rider who does come back knows why they're
        # locked out and to contact support — never let a push failure undo the
        # sweep, so notify only after the deactivations are safely flushed.
        for user, _rider in dormant:
            await self._notifier.notify_milestone(
                user.id,
                title="Your rider account was deactivated",
                body=(
                    "You haven't come online in a while, so your account was "
                    "paused. Contact support to start riding again."
                ),
            )
        if dormant:
            logger.info("inactive_riders_deactivated", count=len(dormant))
        return len(dormant)
