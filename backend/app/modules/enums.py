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
    DeliveryStatus.ACCEPTED: {
        DeliveryStatus.PICKED_UP,
        DeliveryStatus.CANCELLED,
        # Back to the pool. A dispatcher takes a job off a rider several times a
        # day — the bike broke down, the rider has gone quiet, someone better
        # placed came free — and cancelling is the wrong tool for it: it kills
        # the job, its history and the recipient's tracking link, and forces a
        # re-book under a reference nobody waiting has ever seen.
        #
        # Dispatcher-only, and that is enforced rather than assumed: see
        # ``DeliveryService.unassign`` and the refusal in ``advance_by_rider``.
        # A rider must not be able to drop work they no longer fancy back into
        # the pool and keep their acceptance rate.
        DeliveryStatus.PENDING,
    },
    DeliveryStatus.PICKED_UP: {DeliveryStatus.IN_TRANSIT, DeliveryStatus.CANCELLED},
    DeliveryStatus.IN_TRANSIT: {DeliveryStatus.DELIVERED},
    DeliveryStatus.DELIVERED: set(),
    DeliveryStatus.CANCELLED: set(),
    DeliveryStatus.EXPIRED: set(),
}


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
    """Which kind of link an emailed token is good for.

    Doubles as a purpose discriminator within one portal, not only an
    account-type one: a password-reset link and an email-confirmation link
    are both minted for a ``FLEET`` account, but a token minted as one must
    never be spendable as the other — see
    :meth:`~app.modules.email.service.EmailVerificationService.consume`.
    """

    FLEET = "fleet"
    FLEET_PASSWORD_RESET = "fleet_password_reset"


class VerificationStatus(StrEnum):
    """Overall rider verification state, derived from the documents."""

    INCOMPLETE = "incomplete"       # not all documents uploaded yet
    PENDING = "pending"             # everything in, awaiting review
    ACTION_NEEDED = "action_needed"  # at least one document rejected
    APPROVED = "approved"


class TenantStatus(StrEnum):
    """Where a fleet is in its life with us.

    ``PAST_DUE`` and ``SUSPENDED`` are not the same thing and the difference is
    deliberate: a past-due fleet keeps dispatching and tracking for a grace
    period, because a fleet whose customers' parcels are stranded over an
    invoice dispute will never renew, and word travels fast in a small market.
    Suspension blocks *new* bookings only — deliveries already in flight always
    complete, whatever the tenant's billing state.
    """

    TRIAL = "trial"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    SUSPENDED = "suspended"
    CHURNED = "churned"


class BillingMode(StrEnum):
    """Who invoices this fleet.

    ``RESELLER`` short-circuits invoicing entirely: a Ghanaian reseller is the
    merchant locally, collects in cedis through rails a non-resident cannot
    reach, and remits to us. That single flag collapses the collection problem
    (B1), Ghana VAT on non-resident digital services (A4), withholding tax (A5)
    and permanent-establishment risk (A6) — so the code must never assume every
    tenant has an invoice.
    """

    DIRECT = "direct"
    RESELLER = "reseller"


class PlanTier(StrEnum):
    """What a fleet is paying for.

    The ladder is not arbitrary. Everything above ``GROWTH`` unlocks something
    that costs us real money per use — masked-call minutes, WhatsApp templates,
    Google-grade geocoding, SMS on our own credentials — or real time, in the
    case of business-hours support. ``STARTER`` is cheap precisely because the
    fleet brings its own SMS and maps credentials and takes the free
    Photon/OSRM geocoding path.
    """

    STARTER = "starter"
    GROWTH = "growth"
    PRO = "pro"
    PRO_MAX = "pro_max"


class BillingInterval(StrEnum):
    """How often we invoice.

    Quarterly and annual are first-class rather than a discount tier. Collection
    from a Ghanaian SME is manual by design (bank transfer, not a card that the
    bank re-blocks every few days), so fewer collection events is the point —
    not a concession.
    """

    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    ANNUAL = "annual"


class SenderIdStatus(StrEnum):
    """Where a fleet's SMS sender ID is in mobile-network approval.

    Ghanaian sender IDs need network approval — eleven characters, nothing
    resembling a bank or a network — and it takes roughly four weeks. A fleet
    promised its own brand that discovers this in week one has had a bad first
    week, so onboarding starts the application at signature, messages fall back
    to a generic ID meanwhile, and the console shows this status the whole time.
    """

    NONE = "none"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class FleetRole(StrEnum):
    """What a person may do inside their fleet's console.

    Three roles rather than a permission matrix, because a twenty-rider fleet in
    Accra has an owner, the people who work the board, and whoever needs to look
    without being able to break something. Anything finer would be configuration
    nobody sets.

    The column ships before the checks that read it: the console routes that
    enforce it do not exist yet, and a role backfilled later onto live accounts
    is a guess about who those people were.
    """

    #: Signed the contract. Billing, integrations, and adding or removing people.
    OWNER = "owner"
    #: Works the board — assigns jobs, manages riders, sends customer comms.
    DISPATCHER = "dispatcher"
    #: Reads everything, changes nothing.
    VIEWER = "viewer"


class UsageKind(StrEnum):
    """What kind of provider call a metered event was.

    Coarse on purpose: the question this answers is "where did the money go",
    and a taxonomy finer than the invoice it is reconciled against is a
    taxonomy nobody maintains.
    """

    SMS = "sms"
    GEOCODE = "geocode"
    CALL_MINUTE = "call_minute"


class InvoiceStatus(StrEnum):
    """Where an invoice stands.

    ``PART_PAID`` is a first-class state rather than an error, and that is the
    whole of Ghana's withholding tax in one enum member: a customer here
    withholds tax at source and remits it to the GRA, so an invoice can be
    settled in full while less than face value ever reaches our account. Coding
    that as a shortfall would put every correctly-paying customer permanently in
    arrears.
    """

    DRAFT = "draft"
    OPEN = "open"
    PAID = "paid"
    PART_PAID = "part_paid"
    VOID = "void"
    UNCOLLECTIBLE = "uncollectible"


class PaymentRail(StrEnum):
    """How the money actually arrived.

    Five of them, and card is one — never the assumption. Ghanaian banks disable
    international online card payments by default and the setting resets, so a
    product that assumes a card is a product that cannot be paid (risk B1).

    ``BANK_TRANSFER`` is the default and always available: the invoice is
    denominated in cedis, the transfer arrives in our account, and no local
    entity, no PSP and no card is anywhere in the path. The others exist so that
    moving to a reseller or a Ghanaian merchant account later is a new row in
    this enum and an adapter, never a refactor.
    """

    BANK_TRANSFER = "bank_transfer"
    PAYSTACK_GHS = "paystack_ghs"
    MOBILE_MONEY = "mobile_money"
    CARD = "card"
    RESELLER = "reseller"
