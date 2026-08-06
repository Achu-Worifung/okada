"""Dormant-rider cleanup — waitlist riders who stopped coming online.

A region only takes so many riders: every rider assigned to it counts against its
cap, whether or not they still turn up. So a rider who has gone quiet for a long
time is worse than idle — they're holding a scarce spot an active rider can't
have. The nightly sweep here moves those riders to the **waitlist** so their spot
opens up.

Waitlisting is deliberately *not* a ban. The rider keeps a clean record; the
sweep just clears their ``region_id`` (which frees the spot, since the cap counts
by region) and sets ``waitlisted``, which blocks them from going online until
they re-join a region. Re-joining goes through the normal region-assignment cap
check, so a returning rider takes the next open spot (or picks another region if
theirs filled up while they were away) — and that assignment clears the flag.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.core.logging import get_logger
from app.modules.notifications.base import Notifier, NullNotifier
from app.modules.riders.models import RiderModerationEvent
from app.modules.riders.repository import RiderRepository

logger = get_logger(__name__)

# Written into the moderation log so the reason a rider lost their spot is legible
# to support later — a lifecycle record, distinct from a ``ban`` for misconduct.
_MODERATION_ACTION = "waitlist"
_SYSTEM_ACTOR = "system"


class InactiveRiderService:
    """Waitlist riders who have gone dormant, driven by a nightly Celery beat."""

    def __init__(
        self,
        riders: RiderRepository,
        settings: Settings,
        notifier: Notifier | None = None,
    ) -> None:
        self._riders = riders
        self._settings = settings
        self._notifier = notifier or NullNotifier()

    async def waitlist_inactive(self, *, now: datetime | None = None) -> int:
        """Move every rider whose last time online predates the inactivity window
        onto the waitlist, freeing their region spot, and return how many moved.

        A no-op (returns 0) when the window is set to 0, which disables the sweep.
        Idempotent: a waitlisted rider is skipped by the next sweep.
        """
        max_days = self._settings.inactive_rider_max_days
        if not max_days:
            return 0
        now = now or datetime.now(UTC)
        cutoff = now - timedelta(days=max_days)
        dormant = await self._riders.list_inactive(cutoff)
        reason = f"Waitlisted after {max_days} days without coming online."
        for _user, rider in dormant:
            rider.waitlisted = True
            rider.waitlisted_at = now
            # Vacate the region spot (the cap counts assigned riders) and drop
            # them offline — but remember which region it was, so a returning
            # rider is offered their old spot back rather than starting over.
            # Re-claiming it later re-checks the cap and clears the flag, so the
            # spot is genuinely given up until they come back.
            rider.waitlisted_region_id = rider.region_id
            rider.region_id = None
            rider.is_online = False
            self._riders.session.add(
                RiderModerationEvent(
                    user_id=rider.user_id,
                    action=_MODERATION_ACTION,
                    reason=reason,
                    actor=_SYSTEM_ACTOR,
                )
            )
        await self._riders.session.flush()
        # Best-effort heads-up so a returning rider knows their spot was released
        # and how to get back on — never let a push failure undo the sweep, so
        # notify only after the waitlisting is safely flushed.
        for user, _rider in dormant:
            await self._notifier.notify_milestone(
                user.id,
                title="You've been moved to the waitlist",
                body=(
                    "You haven't come online in a while, so your spot went to "
                    "another rider. Re-join a region in the app to start riding "
                    "again."
                ),
            )
        if dormant:
            logger.info("inactive_riders_waitlisted", count=len(dormant))
        return len(dormant)
