"""Delivery orchestration — booking, lifecycle transitions and event publishing.

This service is the only place that knows how a delivery moves through its
lifecycle. It composes the pricing, geo, payment and tracking collaborators
(all injected as interfaces) rather than reaching into them directly.
"""
from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import event as sa_event

from app.core.config import Settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from app.core.logging import get_logger
from app.core.storage import FileStorage
from app.modules.api_keys.emitter import NullWebhookEmitter, WebhookEmitter
from app.modules.calls.base import CallTeardown, NullCallTeardown
from app.modules.deliveries.models import Delivery, DeliveryEvent, DeliveryStop
from app.modules.deliveries.proof import DeliveryProofService
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.routing import Drop, cluster_drops, haversine_km
from app.modules.deliveries.schemas import (
    DeliveryCreate,
    DeliveryRatingCreate,
    DeliveryStatusUpdate,
)
from app.modules.dispatch.dispatcher import Dispatcher, DispatchState, NullDispatcher
from app.modules.enums import (
    DELIVERY_TRANSITIONS,
    DeliveryStatus,
    PaymentStatus,
    StopStatus,
    VerificationMethod,
)
from app.modules.notifications.base import Notifier, NullNotifier
from app.modules.payment_methods.models import SavedPaymentMethod
from app.modules.payment_methods.repository import SavedPaymentMethodRepository
from app.modules.payments.service import PaymentService
from app.modules.pricing.service import PricingService
from app.modules.tracking.broadcaster import (
    DeliveryBroadcaster,
    fleet_channel,
    rider_channel,
)
from app.modules.users.models import User
from app.providers.maps.base import GeoPoint, GeoProvider
from app.providers.sms.base import SmsSender

logger = get_logger(__name__)

# Once a delivery reaches one of these, the trip is over — any masked call
# numbers tied to it must be deactivated.
_TERMINAL_STATUSES = frozenset(
    {DeliveryStatus.DELIVERED, DeliveryStatus.CANCELLED, DeliveryStatus.EXPIRED}
)

# Proof-of-delivery photos are images only.
def _email_for(sender: User) -> str:
    """Paystack requires a customer email; accounts are phone-only, so derive one."""
    digits = "".join(ch for ch in sender.phone if ch.isdigit())
    return f"{digits or sender.id.hex}@okadadrop.com"


def _advance_active_stop(delivery: Delivery) -> DeliveryStop | None:
    """Promote the earliest outstanding waypoint to IN_TRANSIT and return it.

    Exactly one stop is the active leg, so any other stop still marked
    IN_TRANSIT is demoted back to PENDING. Called when the rider picks the
    packages up and again after each drop completes, which means the rider never
    has to declare "I'm starting this leg" — the state follows from the trip.

    Returns None once every stop is delivered; the active leg is then the
    delivery's own final destination, which has no DeliveryStop row.
    """
    nxt = next(
        (s for s in sorted(delivery.stops, key=lambda s: s.sequence)
         if s.status is not StopStatus.DELIVERED),
        None,
    )
    for stop in delivery.stops:
        if stop.status is StopStatus.IN_TRANSIT and stop is not nxt:
            stop.status = StopStatus.PENDING
    if nxt is not None and nxt.status is StopStatus.PENDING:
        nxt.status = StopStatus.IN_TRANSIT
    return nxt


class DeliveryService:
    def __init__(
        self,
        *,
        repository: DeliveryRepository,
        pricing: PricingService,
        geo: GeoProvider,
        payments: PaymentService,
        broadcaster: DeliveryBroadcaster,
        payment_methods: SavedPaymentMethodRepository | None = None,
        dispatcher: Dispatcher | None = None,
        notifier: Notifier | None = None,
        sms_sender: SmsSender | None = None,
        storage: FileStorage | None = None,
        call_teardown: CallTeardown | None = None,
        webhook_emitter: WebhookEmitter | None = None,
        settings: Settings | None = None,
        max_delivery_distance_km: float = 0.0,
    ) -> None:
        self._repository = repository
        self._pricing = pricing
        # A single delivery is one rider end-to-end; a route beyond this is
        # refused at booking. 0 disables the cap.
        self._max_distance_km = max_delivery_distance_km
        self._geo = geo
        self._payments = payments
        self._broadcaster = broadcaster
        self._payment_methods = payment_methods or SavedPaymentMethodRepository(
            repository.session
        )
        self._dispatcher = dispatcher or NullDispatcher()
        self._notifier = notifier or NullNotifier()
        self._proof = DeliveryProofService(
            repository=repository,
            storage=storage,
            sms_sender=sms_sender,
            settings=settings,
        )
        self._call_teardown = call_teardown or NullCallTeardown()
        self._webhook = webhook_emitter or NullWebhookEmitter()

    @staticmethod
    def _require_not_banned(sender: User) -> None:
        """A suspended account can't place an order.

        Sign-in already refuses a banned user, so this catches the gap that leaves:
        a token minted before the ban, still valid until it expires. The sender row
        is already loaded, so the check costs no query.
        """
        if sender.is_banned:
            raise ForbiddenError(
                "This account is suspended and can't place orders. Contact support.",
                details={"reason": "banned"},
            )

    def _drops(self, payload: DeliveryCreate) -> list[Drop]:
        """Every drop in the booking (waypoints + final destination), unordered."""
        return [
            Drop(
                address=s.dropoff_address,
                lat=s.dropoff_lat,
                lng=s.dropoff_lng,
                recipient_name=s.recipient_name,
                recipient_phone=s.recipient_phone,
                package_size=s.package_size,
                package_description=s.package_description,
            )
            for s in payload.additional_stops
        ] + [
            Drop(
                address=payload.dropoff_address,
                lat=payload.dropoff_lat,
                lng=payload.dropoff_lng,
                recipient_name=payload.recipient_name,
                recipient_phone=payload.recipient_phone,
                package_size=payload.package_size,
                package_description=payload.package_description,
            )
        ]

    async def create(self, sender: User, payload: DeliveryCreate) -> Delivery:
        """Price the route, persist the delivery (+ any stops) and initiate payment.

        Always one delivery for one rider — honours the drops in the order given
        (waypoints as supplied, then the final destination). For direction-aware
        splitting across riders, use :meth:`create_order`.
        """
        self._require_not_banned(sender)
        momo = await self._resolve_momo(sender, payload)
        drops = self._drops(payload)
        return await self._create_one(
            sender,
            payload,
            final=drops[-1],
            waypoints=drops[:-1],
            order_group_id=None,
            momo=momo,
            quote_token=payload.quote_token,
        )

    async def create_order(
        self, sender: User, payload: DeliveryCreate
    ) -> list[Delivery]:
        """Book a multi-drop order, splitting divergent drops across riders.

        Drops heading the same way stay on one delivery/one rider; drops that
        diverge in direction become separate deliveries (each dispatched to its
        own rider), linked by a shared ``order_group_id``.
        """
        self._require_not_banned(sender)
        # Resolve the saved payment method up front so a bad id fails the
        # whole order before any delivery row exists.
        momo = await self._resolve_momo(sender, payload)
        clusters = cluster_drops(
            payload.pickup_lat, payload.pickup_lng, self._drops(payload)
        )
        group_id = uuid.uuid4() if len(clusters) > 1 else None
        deliveries: list[Delivery] = []
        for cluster in clusters:
            # Visit each cluster nearest-first; the farthest drop is its final
            # destination, the rest are waypoints.
            ordered = sorted(
                cluster,
                key=lambda d: haversine_km(
                    payload.pickup_lat, payload.pickup_lng, d.lat, d.lng
                ),
            )
            deliveries.append(
                await self._create_one(
                    sender,
                    payload,
                    final=ordered[-1],
                    waypoints=ordered[:-1],
                    order_group_id=group_id,
                    momo=momo,
                )
            )
        return deliveries

    async def _resolve_momo(
        self, sender: User, payload: DeliveryCreate
    ) -> SavedPaymentMethod | None:
        """The sender's saved MoMo account for this booking, if one was chosen."""
        if payload.payment_method_id is None:
            return None
        method = await self._payment_methods.get_for_user(
            payload.payment_method_id, sender.id
        )
        if method is None:
            raise NotFoundError("Payment method not found.")
        return method

    async def _create_one(
        self,
        sender: User,
        payload: DeliveryCreate,
        *,
        final: Drop,
        waypoints: list[Drop],
        order_group_id: uuid.UUID | None,
        momo: SavedPaymentMethod | None = None,
        quote_token: str | None = None,
    ) -> Delivery:
        """Persist one delivery for one rider — ``final`` as the destination,
        ``waypoints`` as ordered earlier stops.

        ``quote_token`` locks the fare: when the sender passes back the signed
        quote they were shown, the delivery is charged that exact fare instead of
        being re-priced, so a rate-card change between quote and booking can't
        move the number. Absent or expired (or on the split-order path, where no
        single quote covers the divided route), the fare is computed fresh at the
        current rate; a tampered or wrong-route token is refused.
        """
        pickup = GeoPoint(payload.pickup_lat, payload.pickup_lng, payload.pickup_address)
        route = [pickup, *(GeoPoint(w.lat, w.lng, w.address) for w in waypoints),
                 GeoPoint(final.lat, final.lng, final.address)]
        distance_km = await self._route_distance_km(route)
        if self._max_distance_km and distance_km > self._max_distance_km:
            raise ValidationError(
                "This delivery is too far for a single rider. Try a closer "
                "drop-off or split it into separate deliveries.",
                details={
                    "distance_km": distance_km,
                    "max_distance_km": self._max_distance_km,
                },
            )
        fare = self._pricing.price_for_booking(
            distance_km, quote_token=quote_token
        )

        delivery = Delivery(
            sender_id=sender.id,
            order_group_id=order_group_id,
            pickup_address=payload.pickup_address,
            pickup_lat=payload.pickup_lat,
            pickup_lng=payload.pickup_lng,
            dropoff_address=final.address,
            dropoff_lat=final.lat,
            dropoff_lng=final.lng,
            package_size=final.package_size,
            package_description=final.package_description,
            recipient_name=final.recipient_name,
            recipient_phone=final.recipient_phone,
            scheduled_at=payload.scheduled_at,
            verification_method=payload.verification_method,
            verification_code=(
                f"{secrets.randbelow(10_000):04d}"
                if payload.verification_method is VerificationMethod.OTP
                else None
            ),
            status=DeliveryStatus.PENDING,
            base_fare=fare.base_fare,
            distance_km=fare.distance_km,
            distance_fee=fare.distance_fee,
            service_fee=fare.service_fee,
            total_fare=fare.total_fare,
            payment_method=payload.payment_method,
            payment_status=PaymentStatus.PENDING,
        )
        await self._repository.add(delivery)

        otp = payload.verification_method is VerificationMethod.OTP
        for index, wp in enumerate(waypoints):
            await self._repository.add_stop(
                DeliveryStop(
                    delivery_id=delivery.id,
                    sequence=index,
                    dropoff_address=wp.address,
                    dropoff_lat=wp.lat,
                    dropoff_lng=wp.lng,
                    recipient_name=wp.recipient_name,
                    recipient_phone=wp.recipient_phone,
                    package_size=wp.package_size,
                    package_description=wp.package_description,
                    status=StopStatus.PENDING,
                    # Each waypoint gets its own handover code under OTP.
                    verification_code=f"{secrets.randbelow(10_000):04d}" if otp else None,
                )
            )

        payment = await self._payments.charge(
            delivery_id=delivery.id,
            method=payload.payment_method,
            amount=fare.total_fare,
            payer_email=_email_for(sender),
            momo=momo,
        )
        delivery.payment_status = payment.status

        await self._append_event(delivery, DeliveryStatus.PENDING, note="Delivery requested")

        # Hand off to the dispatch pipeline. Scheduled deliveries are dispatched at
        # their scheduled time; immediate ones right away.
        self._enqueue_dispatch_after_commit(delivery.id, eta=delivery.scheduled_at)

        return await self._reload(delivery.id)

    async def has_active_job(self, rider_id: uuid.UUID) -> bool:
        """Whether this rider is already carrying a delivery.

        The check a manual assignment needs before handing them a second one —
        ``accept`` itself only guards the *delivery's* state (still PENDING),
        not the rider's.
        """
        return await self._repository.get_active_for_rider(rider_id) is not None

    async def accept(self, delivery_id: uuid.UUID, rider_id: uuid.UUID) -> Delivery:
        """Assign a rider and move PENDING → ACCEPTED (called once an offer is won)."""
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if delivery.status is not DeliveryStatus.PENDING:
            raise ConflictError("Delivery is no longer awaiting a rider.")
        delivery.rider_id = rider_id
        return await self._transition(
            delivery, DeliveryStatusUpdate(status=DeliveryStatus.ACCEPTED, note="Rider assigned")
        )

    async def unassign(
        self,
        delivery_id: uuid.UUID,
        *,
        offers: DispatchState | None = None,
        note: str = "Unassigned by dispatcher",
    ) -> Delivery:
        """Take a job off its rider and return it to the dispatch pool.

        The dispatcher's undo, and deliberately *not* a cancel: the delivery
        keeps its id, its events and its stops, so the recipient's tracking link
        goes on working and gains a line rather than dying. What changes is that
        it has no rider and is offerable again.

        Only reachable from the console. ``advance_by_rider`` refuses this target
        outright, so a rider cannot hand back a job they have gone cold on while
        keeping the acceptance they were credited for.
        """
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if delivery.status is not DeliveryStatus.ACCEPTED:
            raise ConflictError(
                "Only a job a rider has accepted but not yet collected can be "
                "unassigned.",
                details={"status": delivery.status},
            )

        rider_id = delivery.rider_id
        delivery.rider_id = None
        unassigned = await self._transition(
            delivery, DeliveryStatusUpdate(status=DeliveryStatus.PENDING, note=note)
        )

        if rider_id is not None:
            # The rider is not on the sender's tracking channel, so nothing else
            # would tell their job screen the work is no longer theirs. Same
            # message ``cancel`` sends, because from the rider's side it is the
            # same event: this job is over for you.
            await self._broadcaster.publish_channel(
                rider_channel(rider_id),
                {"type": "cancel", "delivery_id": str(delivery_id)},
            )

        # Wipe the dispatch pipeline's memory of this job before re-announcing
        # it. The tried-set outlives the offer, so re-dispatching without this
        # would start from "every nearby rider has already refused" and leave the
        # job sitting in PENDING until it expired.
        if offers is not None:
            await offers.cleanup(delivery_id)
        self._enqueue_dispatch_after_commit(delivery_id, eta=None)
        return unassigned

    async def redispatch(
        self, delivery_id: uuid.UUID, *, offers: DispatchState | None = None
    ) -> Delivery:
        """Put a job back out to the whole pool, forgetting who has refused it.

        Not an alias for :meth:`unassign`, though it was one until the console
        made the difference visible. Unassign starts from a rider holding the
        job; redispatch starts from a job that is **not moving**, and the
        commonest way for that to happen has no rider at all: the dispatch loop
        offered it to everyone nearby, they all declined or timed out, and it
        has sat in PENDING ever since. That is the largest bucket on the
        exceptions strip, and "try again" is the console's only remedy for it —
        so refusing it because nobody had accepted the job would refuse it
        exactly when it is needed.

        From ACCEPTED it is an unassign: the rider loses it and the pool gets
        it back. From PENDING there is no transition to make and no rider to
        tell — the whole job is to clear the tried-set, which is what makes the
        next sweep offer it to riders who have already seen it, and re-announce.
        """
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")

        if delivery.status is DeliveryStatus.ACCEPTED:
            return await self.unassign(
                delivery_id, offers=offers, note="Redispatched"
            )
        if delivery.status is not DeliveryStatus.PENDING:
            raise ConflictError(
                "Only a job that is waiting, or one a rider has accepted but "
                "not yet collected, can be sent out again.",
                details={"status": delivery.status},
            )

        # Already PENDING: no transition, and no rider to tell. Clearing the
        # tried-set is the entire point — without it the next sweep starts from
        # "everyone nearby has already refused" and the job sits exactly where
        # the dispatcher found it.
        if offers is not None:
            await offers.cleanup(delivery_id)
        self._enqueue_dispatch_after_commit(delivery_id, eta=None)
        return delivery

    async def cancel_by_dispatcher(
        self,
        delivery_id: uuid.UUID,
        *,
        offers: DispatchState | None = None,
        note: str = "Cancelled by dispatcher",
    ) -> Delivery:
        """Kill a job the fleet no longer wants delivered.

        Distinct from :meth:`cancel`, which answers "the customer changed their
        mind" and is therefore scoped to the sender who booked. A dispatcher is
        acting for the *fleet*, so the job need only belong to the tenant — the
        row is already tenant-filtered by the time it is loaded, and requiring
        the console's own service account as sender would refuse to cancel a job
        that arrived through the rider app or a partner key, which is most of
        them.

        Two things it does that ``cancel`` does not, and both matter:

        * **The offer state is cleared.** Without it a live offer outlives the
          job, and a rider tapping accept a second later takes a delivery that
          is already dead — from their side an accepted job that immediately
          vanishes, from the recipient's side nothing at all.
        * **The transition table decides what is cancellable**, so an
          ``IN_TRANSIT`` job is refused here exactly as it is everywhere else.
          A rider on the final leg with the parcel in their bag finishes the
          leg; cancelling underneath them would leave somebody's package with
          no delivery to belong to.
        """
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")

        rider_id = delivery.rider_id
        # Not pre-checked against a hand-written list of statuses: ``_transition``
        # reads DELIVERY_TRANSITIONS, which is the single source of truth, and a
        # second copy of the rule here is a second thing to keep in step.
        cancelled = await self._transition(
            delivery,
            DeliveryStatusUpdate(status=DeliveryStatus.CANCELLED, note=note),
        )

        if rider_id is not None:
            await self._broadcaster.publish_channel(
                rider_channel(rider_id),
                {"type": "cancel", "delivery_id": str(delivery_id)},
            )
        if offers is not None:
            await offers.cleanup(delivery_id)
        return cancelled

    async def expire(self, delivery_id: uuid.UUID) -> Delivery | None:
        """Move PENDING → EXPIRED when no rider was found. No-op if already resolved."""
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None or delivery.status is not DeliveryStatus.PENDING:
            return None
        return await self._transition(
            delivery,
            DeliveryStatusUpdate(status=DeliveryStatus.EXPIRED, note="No rider available"),
        )

    async def get_for_sender(self, delivery_id: uuid.UUID, sender_id: uuid.UUID) -> Delivery:
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if delivery.sender_id != sender_id:
            raise ForbiddenError("You do not have access to this delivery.")
        return delivery

    async def list_for_sender(
        self, sender_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[Delivery]:
        return await self._repository.list_for_sender(sender_id, limit=limit, offset=offset)

    async def get_active_for_rider(self, rider_id: uuid.UUID) -> Delivery | None:
        """The rider's current in-progress job — lets a cold-restarted app re-hydrate."""
        return await self._repository.get_active_for_rider(rider_id)

    async def list_for_rider(
        self, rider_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[Delivery]:
        return await self._repository.list_for_rider(rider_id, limit=limit, offset=offset)

    async def earnings_for_rider(self, rider_id: uuid.UUID) -> tuple[int, float]:
        return await self._repository.earnings_for_rider(rider_id)

    async def cancel(self, delivery_id: uuid.UUID, sender_id: uuid.UUID) -> Delivery:
        delivery = await self.get_for_sender(delivery_id, sender_id)
        rider_id = delivery.rider_id
        cancelled = await self._transition(
            delivery,
            DeliveryStatusUpdate(status=DeliveryStatus.CANCELLED, note="Cancelled by sender"),
        )
        if rider_id is not None:
            # The assigned rider isn't on the sender's tracking channel — tell them
            # directly so their job screen doesn't keep waiting on a dead delivery.
            await self._broadcaster.publish_channel(
                rider_channel(rider_id),
                {"type": "cancel", "delivery_id": str(delivery_id)},
            )
        return cancelled

    async def rate(
        self, delivery_id: uuid.UUID, sender_id: uuid.UUID, payload: DeliveryRatingCreate
    ) -> Delivery:
        delivery = await self.get_for_sender(delivery_id, sender_id)
        if delivery.status is not DeliveryStatus.DELIVERED:
            raise ConflictError("Can only rate a delivered order.")
        if delivery.rating is not None:
            raise ConflictError("This delivery has already been rated.")
        delivery.rating = payload.rating
        delivery.rating_note = payload.note
        await self._repository.save(delivery)
        return await self._reload(delivery_id)

    async def update_status(
        self, delivery_id: uuid.UUID, payload: DeliveryStatusUpdate
    ) -> Delivery:
        """Advance the lifecycle (unauthorized demo shim; debug builds only)."""
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        return await self._transition(delivery, payload)

    async def advance_by_rider(
        self,
        delivery_id: uuid.UUID,
        rider_id: uuid.UUID,
        payload: DeliveryStatusUpdate,
    ) -> Delivery:
        """Advance the lifecycle as the assigned rider (picked_up → … → delivered)."""
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if delivery.rider_id != rider_id:
            raise ForbiddenError("You are not the rider for this delivery.")
        if payload.status is DeliveryStatus.PENDING:
            # ACCEPTED → PENDING exists for the dispatcher's unassign and for
            # nothing else. Checked here rather than left to the transition
            # table, because the table cannot see *who* is asking — and a rider
            # returning work to the pool themselves would be handing back the
            # jobs they liked least while keeping the acceptance rate.
            raise ForbiddenError(
                "Ask your dispatcher to reassign this job."
            )
        return await self._transition(delivery, payload)

    async def complete_stop(
        self,
        delivery_id: uuid.UUID,
        rider_id: uuid.UUID,
        stop_id: uuid.UUID,
        *,
        code: str | None = None,
    ) -> Delivery:
        """Mark one waypoint drop-off delivered (the assigned rider, mid-route).

        Enforces the delivery's verification method for this stop: an OTP stop
        needs the recipient's ``code``, a PHOTO stop needs an uploaded photo.
        """
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if delivery.rider_id != rider_id:
            raise ForbiddenError("You are not the rider for this delivery.")
        if delivery.status not in (DeliveryStatus.PICKED_UP, DeliveryStatus.IN_TRANSIT):
            raise ConflictError("The delivery isn't out for delivery yet.")

        stop = next((s for s in delivery.stops if s.id == stop_id), None)
        if stop is None:
            raise NotFoundError("Stop not found.")
        if stop.status is StopStatus.DELIVERED:
            return delivery  # idempotent
        self._proof.check_stop_proof(delivery.verification_method, stop, code)

        stop.status = StopStatus.DELIVERED
        stop.delivered_at = datetime.now(UTC)
        # This leg is done, so the next outstanding drop becomes the active one.
        active = _advance_active_stop(delivery)
        await self._repository.session.flush()

        remaining = sum(1 for s in delivery.stops if s.status is not StopStatus.DELIVERED)
        await self._broadcaster.publish(
            delivery.id,
            {
                "type": "stop_delivered",
                "delivery_id": str(delivery.id),
                "stop_id": str(stop.id),
                "sequence": stop.sequence,
                "stops_remaining": remaining,
                # So a sender watching a shared trip sees their own item flip to
                # "on the way" the moment the previous drop completes.
                "active_stop_id": str(active.id) if active is not None else None,
            },
        )
        return await self._reload(delivery.id)

    async def set_proof_photo(
        self,
        delivery_id: uuid.UUID,
        rider_id: uuid.UUID,
        *,
        data: bytes,
        content_type: str | None,
    ) -> Delivery:
        """The assigned rider uploads the proof-of-delivery photo (before they
        can complete a PHOTO-verified delivery)."""
        await self._proof.set_delivery_photo(
            delivery_id, rider_id, data=data, content_type=content_type
        )
        return await self._reload(delivery_id)

    async def set_stop_proof_photo(
        self,
        delivery_id: uuid.UUID,
        rider_id: uuid.UUID,
        stop_id: uuid.UUID,
        *,
        data: bytes,
        content_type: str | None,
    ) -> Delivery:
        """The assigned rider uploads a waypoint's proof-of-delivery photo."""
        await self._proof.set_stop_photo(
            delivery_id, rider_id, stop_id, data=data, content_type=content_type
        )
        return await self._reload(delivery_id)

    async def load_proof_photo(
        self, delivery_id: uuid.UUID, sender_id: uuid.UUID
    ) -> bytes:
        """Serve the proof photo back to the delivery's sender."""
        delivery = await self.get_for_sender(delivery_id, sender_id)  # owner check
        return await self._proof.load_delivery_photo(delivery)

    async def load_stop_proof_photo(
        self, delivery_id: uuid.UUID, sender_id: uuid.UUID, stop_id: uuid.UUID
    ) -> bytes:
        """Serve a waypoint's proof photo back to the delivery's sender."""
        delivery = await self.get_for_sender(delivery_id, sender_id)  # owner check
        return await self._proof.load_stop_photo(delivery, stop_id)

    # ----- internal helpers -------------------------------------------------

    def _enqueue_dispatch_after_commit(
        self, delivery_id: uuid.UUID, *, eta: datetime | None
    ) -> None:
        """Announce the delivery to the dispatch pipeline once it is visible.

        The Celery worker opens its own DB session, so enqueueing inside the
        booking transaction races the commit: an idle worker can pick the task
        up, read the delivery as absent, and drop it — stranding the booking in
        PENDING. Deferring to ``after_commit`` closes that window.
        """
        dispatcher = self._dispatcher

        @sa_event.listens_for(
            self._repository.session.sync_session, "after_commit", once=True
        )
        def _enqueue(_session: object) -> None:
            dispatcher.enqueue_dispatch(delivery_id, eta=eta)

    def _enqueue_webhook_after_commit(
        self, delivery_id: uuid.UUID, status: DeliveryStatus
    ) -> None:
        """Emit a partner webhook once the transition is visible to other workers.

        Deferred to ``after_commit`` for the same reason as dispatch: the webhook
        task opens its own session and would otherwise race the commit. A no-op
        when no webhook emitter is wired (dev/tests / non-Redis deployments).
        """
        webhook = self._webhook
        status_value = status.value

        @sa_event.listens_for(
            self._repository.session.sync_session, "after_commit", once=True
        )
        def _emit(_session: object) -> None:
            webhook.emit(delivery_id, status_value)

    async def _route_distance_km(self, points: list[GeoPoint]) -> float:
        """Total road distance along an ordered list of points (sum of legs)."""
        total = 0.0
        for a, b in zip(points, points[1:], strict=False):
            total += await self._geo.distance_km(a, b)
        return round(total, 2)

    async def _transition(self, delivery: Delivery, payload: DeliveryStatusUpdate) -> Delivery:
        allowed = DELIVERY_TRANSITIONS[delivery.status]
        if payload.status not in allowed:
            raise ConflictError(
                f"Cannot move delivery from {delivery.status} to {payload.status}.",
                details={"from": delivery.status, "to": payload.status},
            )
        # The final destination can't be completed until every earlier stop is.
        # Tested against DELIVERED rather than PENDING: a stop sitting at
        # IN_TRANSIT is still outstanding, and a PENDING-only check would let the
        # rider close the whole trip with the active leg undelivered.
        if payload.status is DeliveryStatus.DELIVERED and any(
            s.status is not StopStatus.DELIVERED for s in delivery.stops
        ):
            raise ConflictError(
                "Deliver all earlier stops before completing this delivery."
            )
        # Enforce the sender's chosen proof of delivery at completion.
        if payload.status is DeliveryStatus.DELIVERED:
            self._proof.check_delivery_proof(delivery, payload)

        delivery.status = payload.status
        if payload.status is DeliveryStatus.DELIVERED:
            delivery.payment_status = PaymentStatus.PAID
            # Starts the rider's clearing clock and the sender's dispute window.
            # Set once: a transition into DELIVERED is guarded as terminal
            # upstream, but pinning it defensively keeps a replay from moving
            # money that has already cleared back out of reach.
            if delivery.delivered_at is None:
                delivery.delivered_at = datetime.now(UTC)
        # Once the packages are aboard, the first outstanding drop is actively
        # being ridden to, so it stops reading as merely "waiting" to its sender.
        if payload.status in (DeliveryStatus.PICKED_UP, DeliveryStatus.IN_TRANSIT):
            _advance_active_stop(delivery)

        await self._append_event(
            delivery, payload.status, lat=payload.lat, lng=payload.lng, note=payload.note
        )
        # Text every recipient a live tracking link (and the handover PIN, when
        # the delivery uses OTP) the moment a rider is assigned.
        if payload.status is DeliveryStatus.ACCEPTED:
            await self._proof.notify_recipients(delivery)
        # The trip is over — deactivate any masked call numbers so they can't be
        # reused past the delivery. Best-effort: never block the transition.
        if payload.status in _TERMINAL_STATUSES:
            try:
                await self._call_teardown.end_delivery_calls(delivery.id)
            except Exception:  # noqa: BLE001 - teardown must not fail a transition
                logger.warning("call_teardown_failed", delivery_id=str(delivery.id))
        await self._notifier.notify_status(delivery)  # best-effort sender push
        # A rider finishing their very first delivery gets a congratulations,
        # which also cues the app's cash-out walkthrough.
        if payload.status is DeliveryStatus.DELIVERED:
            await self._maybe_celebrate_first_ride(delivery)
        # Notify a partner (if this delivery was booked via the API) of the
        # status change over their webhook — once the row is actually committed.
        self._enqueue_webhook_after_commit(delivery.id, payload.status)
        return await self._reload(delivery.id)

    async def _maybe_celebrate_first_ride(self, delivery: Delivery) -> None:
        """On a rider's *first* completed delivery, congratulate them (once).

        Flips ``rider_first_ride_celebrated`` so the app knows to show the
        cash-out walkthrough right after, and so the congratulations is never
        sent twice. Best-effort — a push failure must not fail the delivery."""
        rider_id = delivery.rider_id
        if rider_id is None:
            return
        user = await self._repository.session.get(User, rider_id)
        if user is None or user.rider_first_ride_celebrated:
            return
        # This delivery's DELIVERED status is already flushed (the event write
        # above flushes), so the count includes it. Exactly 1 ⇒ it's their first.
        completed, _ = await self._repository.earnings_for_rider(rider_id)
        if completed != 1:
            return
        user.rider_first_ride_celebrated = True
        await self._repository.session.flush()
        try:
            await self._notifier.notify_milestone(
                rider_id,
                title="Congratulations on your first delivery! 🎉",
                body="You've completed your first ride. Here's how to cash out "
                "your earnings.",
            )
        except Exception:  # noqa: BLE001 - a push must never fail the transition
            logger.warning("first_ride_celebration_failed", rider_id=str(rider_id))

    async def _append_event(
        self,
        delivery: Delivery,
        status: DeliveryStatus,
        *,
        lat: float | None = None,
        lng: float | None = None,
        note: str | None = None,
    ) -> None:
        event = DeliveryEvent(
            delivery_id=delivery.id, status=status, lat=lat, lng=lng, note=note
        )
        await self._repository.add_event(event)
        payload = {
            "type": "event",
            "delivery_id": str(delivery.id),
            "status": status.value,
            "lat": lat,
            "lng": lng,
            "note": note,
            "created_at": event.created_at.isoformat() if event.created_at else None,
        }
        await self._broadcaster.publish(delivery.id, payload)
        # The same event on the fleet's own channel, so the console board sees
        # every status change without a second code path. Mirrored here rather
        # than at each call site precisely so a transition added later is live on
        # the board by construction instead of by somebody remembering.
        rider_id = delivery.rider_id
        await self._broadcaster.publish_channel(
            fleet_channel(),
            {**payload, "rider_id": str(rider_id) if rider_id else None},
        )

    async def _reload(self, delivery_id: uuid.UUID) -> Delivery:
        delivery = await self._repository.get_with_events(delivery_id)
        assert delivery is not None  # just written in this session
        return delivery
