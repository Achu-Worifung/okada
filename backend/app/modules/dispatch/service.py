"""The dispatch state machine — find a rider for a delivery and hand it over.

Called from two edges:

* Celery tasks drive :meth:`dispatch` (offer to the nearest untried rider, or widen
  the radius, or give up) and :meth:`handle_timeout` (an offer lapsed → try the next).
* HTTP endpoints drive :meth:`accept` and :meth:`decline` when a rider responds.

Every entry point is idempotent and guards on the delivery still being PENDING, so
retries and races cannot double-assign. Offer bookkeeping lives entirely in Redis
(:class:`OfferStore`); the delivery's public status stays PENDING until a rider wins.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.core.exceptions import ConflictError
from app.modules.deliveries.models import Delivery
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.service import DeliveryService
from app.modules.dispatch.dispatcher import Dispatcher
from app.modules.dispatch.offer_store import OfferStore
from app.modules.enums import DeliveryStatus
from app.modules.notifications.base import Notifier, NullNotifier
from app.modules.riders.location_store import NearbyRider, RiderLocationStore
from app.modules.riders.repository import RiderRepository, RiderShiftRepository
from app.modules.riders.service import is_over_hour_limit
from app.modules.tracking.broadcaster import Broadcaster, rider_channel
from app.modules.users.models import User

# Slack on top of the presence TTL before the reconciler trusts "no presence key"
# as proof a rider is gone, covering the gap between a rider flipping online and
# their first heartbeat landing.
_PRESENCE_GRACE_S = 30

# How many nearby riders to pull per attempt so we can skip any that have hit
# their fatigue cap and still offer to the nearest eligible one.
_CANDIDATE_BATCH = 10


def _age_seconds(created_at: datetime) -> float:
    at = created_at if created_at.tzinfo else created_at.replace(tzinfo=UTC)
    return (datetime.now(UTC) - at).total_seconds()


class DispatchService:
    def __init__(
        self,
        *,
        repository: DeliveryRepository,
        deliveries: DeliveryService,
        locations: RiderLocationStore,
        riders: RiderRepository,
        offers: OfferStore,
        broadcaster: Broadcaster,
        dispatcher: Dispatcher,
        settings: Settings,
        shifts: RiderShiftRepository | None = None,
        notifier: Notifier | None = None,
    ) -> None:
        self._repo = repository
        self._deliveries = deliveries
        self._locations = locations
        self._riders = riders
        self._shifts = shifts
        self._offers = offers
        self._broadcaster = broadcaster
        self._dispatcher = dispatcher
        self._settings = settings
        self._notifier = notifier or NullNotifier()

    # ----- Celery-driven -----------------------------------------------------

    async def dispatch(self, delivery_id: uuid.UUID) -> None:
        """Offer to the nearest untried rider; widen or expire when none respond."""
        delivery = await self._repo.get(delivery_id)
        if delivery is None:
            return
        if delivery.status is not DeliveryStatus.PENDING:
            await self._offers.cleanup(delivery_id)  # accepted/cancelled elsewhere
            return
        if _age_seconds(delivery.created_at) > self._settings.dispatch_deadline_s:
            await self._expire(delivery_id)
            return

        radius = await self._offers.get_radius(delivery_id) or self._settings.dispatch_radius_km
        tried = await self._offers.get_tried(delivery_id)
        candidates = await self._locations.nearby(
            delivery.pickup_lat,
            delivery.pickup_lng,
            radius_km=radius,
            limit=_CANDIDATE_BATCH,
            exclude=tried,
        )

        rider = await self._nearest_eligible(delivery_id, candidates)
        if rider is None:
            # No eligible untried rider in range — widen (capped) and retry
            # after a backoff.
            next_radius = min(
                radius + self._settings.dispatch_radius_step_km,
                self._settings.dispatch_radius_max_km,
            )
            await self._offers.set_radius(delivery_id, next_radius)
            self._dispatcher.enqueue_dispatch(
                delivery_id, countdown=self._settings.dispatch_retry_backoff_s
            )
            return

        event = self._offer_event(delivery, rider)
        # The key must outlive the countdown: if it expired first, the timeout
        # task would find nothing and the delivery would never be re-dispatched.
        ttl_s = self._settings.dispatch_offer_timeout_s + self._settings.dispatch_offer_grace_s
        await self._offers.create_offer(
            delivery_id, rider.user_id, ttl_s=ttl_s, event=event
        )
        await self._broadcaster.publish_channel(rider_channel(rider.user_id), event)
        await self._notifier.notify_offer(rider.user_id, delivery)  # push (offline reach)
        self._dispatcher.schedule_timeout(
            delivery_id, rider.user_id, countdown=self._settings.dispatch_offer_timeout_s
        )

    async def _nearest_eligible(
        self, delivery_id: uuid.UUID, candidates: list[NearbyRider]
    ) -> NearbyRider | None:
        """The nearest candidate who hasn't hit their fatigue cap.

        A rider over their daily hour limit is never offered work and is marked
        tried, so widening the radius doesn't reconsider them for this delivery.
        """
        for cand in candidates:
            if self._shifts is not None and await is_over_hour_limit(
                self._shifts, cand.user_id, self._settings
            ):
                await self._offers.add_tried(delivery_id, cand.user_id)
                continue
            return cand
        return None

    async def handle_timeout(self, delivery_id: uuid.UUID, rider_id: uuid.UUID) -> None:
        """An offer window elapsed — if still outstanding, move to the next rider."""
        current = await self._offers.get_offer(delivery_id)
        if current is not None and current != rider_id:
            return  # a newer offer superseded this one
        if current is None:
            # The key is already gone: accepted or declined (both re-dispatch or
            # finish elsewhere), or its TTL lapsed before this task ran. Only the
            # last strands the delivery — it is still PENDING with no further
            # task scheduled — so recover it here. The extra enqueue in the
            # accept/decline cases is harmless: dispatch() re-checks status and
            # skips riders already tried.
            delivery = await self._repo.get(delivery_id)
            if delivery is None or delivery.status is not DeliveryStatus.PENDING:
                return
        else:
            await self._offers.clear_offer(delivery_id, rider_id)
        await self._offers.add_tried(delivery_id, rider_id)
        self._dispatcher.enqueue_dispatch(delivery_id)

    async def reap_stale_riders(self) -> int:
        """Drop riders who stopped heartbeating from both presence and the DB flag.

        A rider who force-quits, crashes, or loses signal never gets to POST
        ``/riders/online {is_online: false}``. Their Redis presence key expires on
        its own — so dispatch stops offering them work within the TTL — but
        ``riders.is_online`` would stay true forever, leaving phantom riders in the
        admin dashboard's online count. Reconcile the flag against presence here,
        since this is already the scheduled sweep for exactly this kind of decay.

        Returns the number of stale GEO members dropped.
        """
        removed = await self._locations.reap_stale()
        await self._mark_absent_riders_offline()
        return removed

    async def _mark_absent_riders_offline(self) -> int:
        """Clear ``is_online`` for riders whose availability window has lapsed.

        Reconciled against availability, not live presence, so the DB flag (and the
        admin online count) matches the eligibility dispatch actually uses — a rider
        who backgrounds the app isn't reported offline while still being offered work.
        """
        cutoff = datetime.now(UTC) - timedelta(
            seconds=self._settings.rider_available_ttl_s + _PRESENCE_GRACE_S
        )
        marked = 0
        for rider in await self._riders.list_online_settled(cutoff):
            if await self._locations.is_available(rider.user_id):
                continue
            rider.is_online = False
            # They were online right up to when presence lapsed, so stamp the
            # "last seen working" clock now — otherwise a rider who crashed after
            # a long online stretch would look dormant to the inactivity sweep.
            rider.last_online_at = datetime.now(UTC)
            marked += 1
        return marked

    # ----- HTTP-driven -------------------------------------------------------

    async def accept(self, delivery_id: uuid.UUID, rider_id: uuid.UUID) -> Delivery:
        """A rider accepts their offer. Atomic — exactly one rider can win."""
        # Belt-and-braces against a rider banned while an offer was in flight:
        # the go-online gate already keeps banned riders from being dispatched,
        # but an outstanding offer could still be accepted before its TTL lapses.
        rider_user = await self._repo.session.get(User, rider_id)
        if rider_user is not None and rider_user.is_banned:
            await self._offers.clear_offer(delivery_id, rider_id)
            raise ConflictError("This offer is no longer available.")
        if not await self._offers.claim_offer(delivery_id, rider_id):
            raise ConflictError("This offer is no longer available.")
        delivery = await self._deliveries.accept(delivery_id, rider_id)
        await self._offers.clear_rider_offer(rider_id)
        await self._offers.cleanup(delivery_id)
        return delivery

    async def decline(self, delivery_id: uuid.UUID, rider_id: uuid.UUID) -> None:
        """A rider declines — record it and immediately try the next candidate."""
        if await self._offers.get_offer(delivery_id) != rider_id:
            raise ConflictError("No active offer for this rider.")
        await self._offers.clear_offer(delivery_id, rider_id)
        await self._offers.add_tried(delivery_id, rider_id)
        self._dispatcher.enqueue_dispatch(delivery_id)

    # ----- internal ----------------------------------------------------------

    async def _expire(self, delivery_id: uuid.UUID) -> None:
        await self._deliveries.expire(delivery_id)  # PENDING → EXPIRED + broadcast
        await self._offers.cleanup(delivery_id)

    def _offer_event(self, delivery: Delivery, rider: NearbyRider) -> dict:
        return {
            "type": "offer",
            "delivery_id": str(delivery.id),
            "pickup": {
                "address": delivery.pickup_address,
                "lat": delivery.pickup_lat,
                "lng": delivery.pickup_lng,
            },
            "dropoff": {
                "address": delivery.dropoff_address,
                "lat": delivery.dropoff_lat,
                "lng": delivery.dropoff_lng,
            },
            "package_size": delivery.package_size.value,
            "total_fare": delivery.total_fare,
            "distance_km": delivery.distance_km,
            "expires_in_s": self._settings.dispatch_offer_timeout_s,
            "rider_distance_km": round(rider.distance_km, 3),
        }
