"""Business logic for rider disputes — the sender-facing filing/listing and the
operator-facing triage the admin console drives."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.core.config import Settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.logging import get_logger
from app.modules.deliveries.models import Delivery
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.disputes.models import RiderDispute
from app.modules.disputes.repository import DisputeRepository
from app.modules.disputes.schemas import (
    AdminDisputePage,
    AdminDisputeRead,
    DisputeCreate,
    DisputeResolve,
)
from app.modules.disputes.window import is_past_deadline
from app.modules.enums import (
    DISPUTE_CLOSED_STATUSES,
    DeliveryStatus,
    DisputeOutcome,
    DisputeStatus,
    PaymentMethod,
    PaymentStatus,
)
from app.modules.notifications.base import Notifier, NullNotifier
from app.modules.payments.repository import PaymentRepository
from app.modules.users.models import User
from app.providers.payments_paystack.base import PaystackProvider

logger = get_logger(__name__)


class DisputeService:
    def __init__(
        self,
        repository: DisputeRepository,
        deliveries: DeliveryRepository,
        *,
        payments: PaymentRepository | None = None,
        paystack: PaystackProvider | None = None,
        notifier: Notifier | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._repo = repository
        self._deliveries = deliveries
        self._payments = payments
        self._paystack = paystack
        self._notifier = notifier or NullNotifier()
        # Defaults leave the filing window switched off, so a caller that
        # doesn't care about escrow (or a test) gets the old unbounded behaviour
        # rather than a deadline it never asked for.
        self._settings = settings or Settings(dispute_window_hours=0)

    # --- Sender-facing ----------------------------------------------------

    async def open(self, sender_id: uuid.UUID, payload: DisputeCreate) -> RiderDispute:
        """File a dispute about the rider on one of the sender's deliveries.

        Filing freezes the rider's fare for this delivery until an operator
        closes the case, so it is deliberately bounded: only the sender, only
        once, only on a delivery that actually completed, and only inside the
        filing window. Without the deadline a fare could be frozen years after
        the rider spent it.
        """
        delivery = await self._deliveries.get(payload.delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if delivery.sender_id != sender_id:
            raise ForbiddenError("You do not have access to this delivery.")
        if delivery.rider_id is None:
            raise ConflictError(
                "This delivery had no rider assigned, so there's nothing to dispute."
            )
        if delivery.status is not DeliveryStatus.DELIVERED:
            raise ConflictError(
                "This delivery hasn't been completed yet — cancel it or contact "
                "support instead."
            )
        self._check_filing_window(delivery)
        # One dispute per (delivery, sender): a second complaint about the same
        # order is a comment on the first, not a new case.
        existing = await self._repo.get_for_delivery_by_sender(
            payload.delivery_id, sender_id
        )
        if existing is not None:
            raise ConflictError("You've already opened a dispute for this delivery.")
        dispute = RiderDispute(
            delivery_id=delivery.id,
            sender_id=sender_id,
            rider_id=delivery.rider_id,
            reason=payload.reason,
            description=payload.description.strip(),
            status=DisputeStatus.OPEN,
        )
        dispute = await self._repo.add(dispute)
        await self._tell_rider(
            delivery.rider_id,
            title="A delivery is under review",
            body=(
                f"GH₵{delivery.total_fare:.2f} from a recent delivery is on hold "
                "while we look into a report from the sender. We'll let you know "
                "as soon as it's settled."
            ),
        )
        return dispute

    def _check_filing_window(self, delivery: Delivery) -> None:
        """Reject a complaint filed too long after the delivery completed.

        Shares :func:`is_past_deadline` with the sender's delivery read, so the
        deadline the app shows is the deadline this enforces.
        """
        if is_past_deadline(delivery, self._settings):
            raise ConflictError(
                f"Deliveries can only be disputed within "
                f"{self._settings.dispute_window_hours} hours of drop-off. "
                "Contact support if you still need help with this one."
            )

    async def _tell_rider(self, rider_id: uuid.UUID, *, title: str, body: str) -> None:
        """Best-effort push. Money moving under a rider without a word is how
        trust goes; a failed push must still never fail the transaction."""
        try:
            await self._notifier.notify_milestone(rider_id, title=title, body=body)
        except Exception:  # noqa: BLE001 - a push must never fail the write
            logger.warning("dispute_rider_notify_failed", rider_id=str(rider_id))

    async def list_for_sender(
        self, sender_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[RiderDispute]:
        return await self._repo.list_for_sender(sender_id, limit=limit, offset=offset)

    async def get_for_sender(
        self, dispute_id: uuid.UUID, sender_id: uuid.UUID
    ) -> RiderDispute:
        dispute = await self._repo.get(dispute_id)
        if dispute is None:
            raise NotFoundError("Dispute not found.")
        if dispute.sender_id != sender_id:
            raise ForbiddenError("You do not have access to this dispute.")
        return dispute

    # --- Admin-facing -----------------------------------------------------

    async def list_for_admin(
        self, *, status: DisputeStatus | None, limit: int, offset: int
    ) -> AdminDisputePage:
        total = await self._repo.count(status=status)
        open_total = await self._repo.open_count()
        rows = await self._repo.list_with_context(
            status=status, limit=limit, offset=offset
        )
        return AdminDisputePage(
            total=total,
            open_total=open_total,
            items=[self._admin_row(d, s, r, dl) for d, s, r, dl in rows],
        )

    async def get_for_admin(self, dispute_id: uuid.UUID) -> AdminDisputeRead:
        found = await self._repo.get_with_context(dispute_id)
        if found is None:
            raise NotFoundError("Dispute not found.")
        return self._admin_row(*found)

    async def resolve(
        self, dispute_id: uuid.UUID, payload: DisputeResolve, *, actor: str
    ) -> RiderDispute:
        """Advance or close a dispute. Banning the rider is orchestrated by the
        caller (the admin router) so ban logic stays in one place.

        Closing decides the held fare. DISMISSED means no fault was found, so
        the money was always the rider's; RESOLVED carries the operator's
        explicit outcome. Releasing needs no write at all — the hold is a
        predicate over open-or-refunded disputes, so a closed one simply stops
        matching and the fare rejoins the balance.
        """
        dispute = await self._repo.get(dispute_id)
        if dispute is None:
            raise NotFoundError("Dispute not found.")
        if dispute.status in DISPUTE_CLOSED_STATUSES:
            raise ConflictError("This dispute is already closed.")

        closing = payload.status in DISPUTE_CLOSED_STATUSES
        # Dismissing is "no fault found", which is the same decision about the
        # money as releasing it — the schema doesn't make the operator restate it.
        outcome = payload.outcome or (
            DisputeOutcome.RELEASE_TO_RIDER if closing else None
        )

        delivery = await self._deliveries.get(dispute.delivery_id)
        # Refund before writing the outcome. If Paystack refuses, the dispute
        # stays open and the fare stays held — the alternative is a case marked
        # "refunded" with the sender's money still on the platform.
        if closing and outcome is DisputeOutcome.REFUND_SENDER:
            await self._refund_sender(delivery)

        dispute.status = payload.status
        if closing:
            dispute.outcome = outcome
            dispute.resolution_note = payload.note
            dispute.resolved_by = actor
            dispute.resolved_at = datetime.now(UTC)
        await self._repo.session.flush()

        if closing and delivery is not None and delivery.rider_id is not None:
            await self._tell_rider(
                delivery.rider_id,
                **_closing_message(outcome, delivery.total_fare),
            )
        return dispute

    async def _refund_sender(self, delivery: Delivery | None) -> None:
        """Return the fare to the sender through the provider that took it.

        Deliberately strict. An operator who chose "refund the sender" is
        telling the sender their money is coming back, so every way this can
        fail to move money raises instead of passing quietly.
        """
        if delivery is None:
            raise NotFoundError("The disputed delivery no longer exists.")
        if delivery.payment_method is PaymentMethod.CASH:
            raise ConflictError(
                "This delivery was paid in cash, so there is nothing to refund "
                "through Paystack. Settle it directly and dismiss or resolve "
                "this dispute as release_to_rider."
            )
        if delivery.payment_status is PaymentStatus.REFUNDED:
            raise ConflictError("This delivery has already been refunded.")
        if delivery.payment_status is not PaymentStatus.PAID:
            raise ConflictError(
                "This delivery was never paid, so there is nothing to refund."
            )
        if self._payments is None or self._paystack is None:
            raise ConflictError("Refunds are not configured on this deployment.")

        payments = await self._payments.list_for_delivery(delivery.id)
        settled = next(
            (
                p
                for p in payments
                if p.status is PaymentStatus.PAID and p.provider_ref
            ),
            None,
        )
        if settled is None:
            raise ConflictError(
                "No settled payment with a provider reference was found for this "
                "delivery, so it cannot be refunded automatically."
            )

        # ProviderError propagates: a refund we could not place must not be
        # recorded as one we did.
        await self._paystack.refund(
            reference=settled.provider_ref, amount=settled.amount
        )
        settled.status = PaymentStatus.REFUNDED
        delivery.payment_status = PaymentStatus.REFUNDED

    # --- serialization ----------------------------------------------------

    @staticmethod
    def _admin_row(
        dispute: RiderDispute,
        sender: User | None,
        rider: User | None,
        delivery: Delivery | None,
    ) -> AdminDisputeRead:
        return AdminDisputeRead(
            id=dispute.id,
            delivery_id=dispute.delivery_id,
            rider_id=dispute.rider_id,
            reason=dispute.reason,
            description=dispute.description,
            status=dispute.status,
            outcome=dispute.outcome,
            resolution_note=dispute.resolution_note,
            created_at=dispute.created_at,
            resolved_at=dispute.resolved_at,
            sender_id=dispute.sender_id,
            sender_name=sender.name if sender else None,
            sender_phone=sender.phone if sender else None,
            rider_name=rider.name if rider else None,
            rider_phone=rider.phone if rider else None,
            rider_banned=rider.is_banned if rider else False,
            pickup_address=delivery.pickup_address if delivery else "",
            dropoff_address=delivery.dropoff_address if delivery else "",
            delivery_status=delivery.status.value if delivery else "",
            total_fare=delivery.total_fare if delivery else 0.0,
        )


def _closing_message(outcome: DisputeOutcome | None, fare: float) -> dict[str, str]:
    """What the rider is told when a case against them closes.

    Both endings are stated plainly. A rider whose fare was released should hear
    it as settled rather than as a narrow escape, and one whose fare went back
    to the sender is owed the reason in the same breath as the number — finding
    out from a balance that quietly failed to move is worse than being told.
    """
    if outcome is DisputeOutcome.REFUND_SENDER:
        return {
            "title": "A delivery was refunded",
            "body": (
                f"After reviewing a report from the sender, GH₵{fare:.2f} from a "
                "recent delivery has been returned to them. Contact support if "
                "you think this is wrong."
            ),
        }
    return {
        "title": "Your delivery is cleared",
        "body": (
            f"We've finished reviewing a recent delivery. GH₵{fare:.2f} is back "
            "in your available balance."
        ),
    }
