"""Domain enumerations shared across the delivery aggregate.

Kept in one place so the API schemas, ORM models and Flutter client stay in
agreement on the canonical string values.
"""
from __future__ import annotations

from enum import StrEnum


class UserRole(StrEnum):
    SENDER = "sender"
    RIDER = "rider"


class RiderPayMode(StrEnum):
    """How a rider is compensated.

    During launch riders are paid a flat hourly wage for the time they spend on
    shift; once the market matures they move to the standard per-delivery model
    (a cut of each fare). A rider's mode is set at onboarding (from the launch
    default) and can be switched by an operator from the admin console.
    """

    HOURLY = "hourly"              # launch: paid for time on shift
    PER_DELIVERY = "per_delivery"  # steady state: paid per completed delivery


class PackageSize(StrEnum):
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


class DeliveryStatus(StrEnum):
    """Lifecycle of a delivery from request to completion."""

    PENDING = "pending"        # created, finding a rider
    ACCEPTED = "accepted"      # a rider is on the way to pickup
    PICKED_UP = "picked_up"    # rider has the package
    IN_TRANSIT = "in_transit"  # heading to drop-off
    DELIVERED = "delivered"    # completed
    CANCELLED = "cancelled"
    EXPIRED = "expired"        # no rider could be found before the deadline


# Allowed forward transitions — the single source of truth for lifecycle rules.
DELIVERY_TRANSITIONS: dict[DeliveryStatus, set[DeliveryStatus]] = {
    DeliveryStatus.PENDING: {
        DeliveryStatus.ACCEPTED,
        DeliveryStatus.CANCELLED,
        DeliveryStatus.EXPIRED,
    },
    DeliveryStatus.ACCEPTED: {DeliveryStatus.PICKED_UP, DeliveryStatus.CANCELLED},
    DeliveryStatus.PICKED_UP: {DeliveryStatus.IN_TRANSIT, DeliveryStatus.CANCELLED},
    DeliveryStatus.IN_TRANSIT: {DeliveryStatus.DELIVERED},
    DeliveryStatus.DELIVERED: set(),
    DeliveryStatus.CANCELLED: set(),
    DeliveryStatus.EXPIRED: set(),
}


class OrderStatus(StrEnum):
    """Lifecycle of a marketplace order, from checkout to hand-off.

    An order is placed (and paid) by a customer, worked through preparation by
    the seller, and — once marked ready — spawns a delivery that carries it to
    the customer. The tail states (``OUT_FOR_DELIVERY``, ``DELIVERED``) are
    driven by the linked delivery's own lifecycle, so rider tracking is never
    duplicated here.
    """

    PLACED = "placed"                    # paid, waiting for the seller to accept
    ACCEPTED = "accepted"                # seller confirmed the order
    PREPARING = "preparing"              # seller is putting it together
    READY = "ready"                      # ready for pickup — a delivery is dispatched
    OUT_FOR_DELIVERY = "out_for_delivery"  # a rider has the order (from the delivery)
    DELIVERED = "delivered"              # completed (from the delivery)
    CANCELLED = "cancelled"


# Allowed forward transitions — the single source of truth for order lifecycle
# rules, mirroring DELIVERY_TRANSITIONS.
ORDER_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PLACED: {OrderStatus.ACCEPTED, OrderStatus.CANCELLED},
    OrderStatus.ACCEPTED: {OrderStatus.PREPARING, OrderStatus.CANCELLED},
    OrderStatus.PREPARING: {OrderStatus.READY, OrderStatus.CANCELLED},
    OrderStatus.READY: {OrderStatus.OUT_FOR_DELIVERY, OrderStatus.CANCELLED},
    OrderStatus.OUT_FOR_DELIVERY: {OrderStatus.DELIVERED, OrderStatus.CANCELLED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}

# Orders in these states can still be cancelled by the customer (before a rider
# is carrying the goods).
ORDER_CANCELLABLE_STATUSES: set[OrderStatus] = {
    OrderStatus.PLACED,
    OrderStatus.ACCEPTED,
    OrderStatus.PREPARING,
    OrderStatus.READY,
}


class StoreCategory(StrEnum):
    """The marketplace taxonomy a store (and, optionally, an item) is filed under.

    A fixed, code-owned taxonomy — small and stable enough not to need a table or
    admin CRUD. Browse filters and "same-category" recommendations key off it.
    If merchants ever need to define their own categories, this enum is the thing
    that has to change (and a migration to a real table with it).
    """

    RESTAURANT = "restaurant"
    GROCERY = "grocery"
    PHARMACY = "pharmacy"
    ELECTRONICS = "electronics"
    FASHION = "fashion"
    HOME = "home"
    OTHER = "other"


class AttributeType(StrEnum):
    """How a catalog attribute's values are picked and drawn.

    Unlike :class:`StoreCategory` — a fixed taxonomy the marketplace owns — an
    attribute is defined by the seller ("Size", "Spice level", "Colour"), so the
    *values* live in a table. This enum only says how the dashboard renders the
    picker for them: a plain list, a row of colour swatches, or a free value
    typed per variant.
    """

    SELECT = "select"
    COLOR = "color"
    TEXT = "text"


class ReviewStatus(StrEnum):
    """Moderation state of a store review.

    Reviews are published immediately (``published``) but an operator can hide
    one (``rejected``); ``pending`` exists for a future pre-moderation switch.
    """

    PENDING = "pending"
    PUBLISHED = "published"
    REJECTED = "rejected"


class WaitlistRole(StrEnum):
    """Which side of the marketplace a pre-launch signup is here for.

    The three audiences the product actually serves. It is the one field that
    decides what a launch invite says — a rider is told where to bring their
    bike, a seller how to get their shop live, a buyer that the app is open —
    so it is collected up front rather than inferred later.
    """

    BUYER = "buyer"
    SELLER = "seller"
    RIDER = "rider"


class StopStatus(StrEnum):
    """State of a single drop-off within a multi-stop delivery.

    Tracked per stop so a sender following a shared trip can tell whether their
    particular item is still waiting on the bike or actually on its way to them
    — one okada carries several packages, and "out for delivery" means something
    different for each of them.
    """

    PENDING = "pending"          # on the bike, not yet the leg being ridden
    IN_TRANSIT = "in_transit"    # this is the drop the rider is heading to now
    DELIVERED = "delivered"      # handed over


# Exactly one stop is IN_TRANSIT at a time — the active leg. A stop may also go
# straight from PENDING to DELIVERED, since a rider can complete a drop the
# moment they arrive without the trip ever advancing that stop to the active leg.
STOP_TRANSITIONS: dict[StopStatus, set[StopStatus]] = {
    StopStatus.PENDING: {StopStatus.IN_TRANSIT, StopStatus.DELIVERED},
    StopStatus.IN_TRANSIT: {StopStatus.DELIVERED},
    StopStatus.DELIVERED: set(),
}


class PaymentMethod(StrEnum):
    CASH = "cash"
    PAYSTACK = "paystack"


class PaymentStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"
    # Money returned to the sender after a dispute was upheld. Distinct from
    # FAILED, which means it never settled in the first place — the two look
    # identical on a balance sheet and are opposites in a support conversation.
    REFUNDED = "refunded"


class MomoProvider(StrEnum):
    """Ghanaian Mobile Money networks a payment method can belong to."""

    MTN = "mtn"
    VODAFONE = "vodafone"
    AIRTELTIGO = "airteltigo"


class PayoutStatus(StrEnum):
    """Lifecycle of a rider withdrawal."""

    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"


class VerificationMethod(StrEnum):
    """How a delivery's handover is confirmed, chosen by the sender at booking."""

    NONE = "none"      # rider marks delivered, no proof (default)
    OTP = "otp"        # recipient is texted a code; rider enters it to complete
    PHOTO = "photo"    # rider uploads a proof-of-delivery photo to complete


class DisputeReason(StrEnum):
    """Why a sender is disputing the rider on one of their deliveries."""

    DAMAGED = "damaged"                # package arrived damaged
    LOST = "lost"                      # package never arrived / went missing
    NOT_DELIVERED = "not_delivered"    # marked delivered but nothing received
    LATE = "late"                      # unreasonably late
    RUDE_BEHAVIOUR = "rude_behaviour"  # unprofessional / abusive conduct
    UNSAFE_RIDING = "unsafe_riding"    # dangerous riding
    OVERCHARGED = "overcharged"        # asked for more than the fare
    OTHER = "other"


class DisputeStatus(StrEnum):
    """Where a dispute is in the operator's review pipeline."""

    OPEN = "open"                # filed by the sender, not yet triaged
    UNDER_REVIEW = "under_review"  # an operator is looking into it
    RESOLVED = "resolved"        # closed with action taken
    DISMISSED = "dismissed"      # closed with no action (no fault found)


# A dispute is closed (no further operator action) in these states.
DISPUTE_CLOSED_STATUSES: set[DisputeStatus] = {
    DisputeStatus.RESOLVED,
    DisputeStatus.DISMISSED,
}


class DisputeOutcome(StrEnum):
    """Where the disputed fare goes once an operator closes the case.

    Deliberately a separate axis from :class:`DisputeStatus`. RESOLVED means
    "closed with action taken", and that action might be a ban, a warning, or a
    refund — none of which can be told apart from the status alone. Money needs
    an answer that is stated, not inferred, so the operator picks one.
    """

    RELEASE_TO_RIDER = "release_to_rider"  # no fault found — the fare is theirs
    REFUND_SENDER = "refund_sender"        # upheld — the fare goes back


class DocumentType(StrEnum):
    """The documents a rider must submit to get verified."""

    GHANA_CARD = "ghana_card"
    LICENSE = "license"
    INSURANCE = "insurance"
    SELFIE = "selfie"


class DocumentStatus(StrEnum):
    """Review state of one submitted rider document."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class EmailAudience(StrEnum):
    """Which kind of portal account an email verification belongs to.

    Developer accounts and seller accounts are two separate tables that happen
    to share a login shape, so one address can legitimately be both a partner
    and a shop. The audience is what keeps those two verifications apart —
    confirming a store's address must not silently unlock an API key.
    """

    DEVELOPER = "developer"
    SELLER = "seller"


class VerificationStatus(StrEnum):
    """Overall rider verification state, derived from the documents."""

    INCOMPLETE = "incomplete"       # not all documents uploaded yet
    PENDING = "pending"             # everything in, awaiting review
    ACTION_NEEDED = "action_needed"  # at least one document rejected
    APPROVED = "approved"
