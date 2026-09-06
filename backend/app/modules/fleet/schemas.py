"""Pydantic schemas for the developer portal."""
from __future__ import annotations

import re
import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, computed_field, field_validator

from app.modules.admin.schemas import AdminDeliveryDetail, AdminDeliveryRead
from app.modules.deliveries.schemas import DeliveryCreate
from app.modules.enums import FleetRole, SenderIdStatus

# Deliberately permissive: this is a shape check, not an address validator. The
# only address that matters is one the developer can actually read, and nothing
# here is sent by mail — so a regex beats pulling in `email-validator`.
_EMAIL = re.compile(r"^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$")

MIN_PASSWORD_LENGTH = 10


def normalise_email(value: str) -> str:
    """Trim and lower-case, so ``Ama@Shop.GH`` and ``ama@shop.gh`` are one account."""
    return value.strip().lower()


class FleetRegisterRequest(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=200)
    company: str = Field(min_length=1, max_length=120)

    @field_validator("email")
    @classmethod
    def _check_email(cls, value: str) -> str:
        value = normalise_email(value)
        if not _EMAIL.match(value):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("company")
    @classmethod
    def _trim_company(cls, value: str) -> str:
        return value.strip()


class FleetLoginRequest(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(max_length=200)
    # Which fleet's console this sign-in is for — the tenant slug, carried from
    # the console subdomain by the `/api/session` proxy. Omitted on the apex,
    # where sign-in means the founding tenant, so single-deployment installs and
    # the developer portal keep working unchanged. Mirrors the `fleet` code on
    # the mobile auth path (`app/modules/auth`).
    fleet: str | None = Field(default=None, max_length=63)

    @field_validator("email")
    @classmethod
    def _normalise(cls, value: str) -> str:
        return normalise_email(value)

    @field_validator("fleet")
    @classmethod
    def _clean_fleet(cls, value: str | None) -> str | None:
        if value is None:
            return None
        slug = value.strip().lower()
        return slug or None


class PasswordResetRequest(BaseModel):
    """Ask for a reset link. Answered the same way whether or not the address
    has an account here — see ``FleetUserService.request_password_reset``."""

    email: str = Field(max_length=255)
    # Same shape and the same reason as FleetLoginRequest.fleet: the console
    # proxy carries it from the subdomain, so this form needs no dropdown of
    # fleets to guess from.
    fleet: str | None = Field(default=None, max_length=63)

    @field_validator("email")
    @classmethod
    def _normalise(cls, value: str) -> str:
        return normalise_email(value)

    @field_validator("fleet")
    @classmethod
    def _clean_fleet(cls, value: str | None) -> str | None:
        if value is None:
            return None
        slug = value.strip().lower()
        return slug or None


class PasswordResetSentResponse(BaseModel):
    """Deliberately the same shape whatever the address turned out to be —
    see ``PasswordResetRequest``."""

    message: str = "If that email has a console account, a reset link is on its way."


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=16, max_length=512)
    new_password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=200)


class FleetUserRead(BaseModel):
    """The signed-in account. Never carries the password hash."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    company: str
    created_at: datetime
    last_login_at: datetime | None
    email_verified_at: datetime | None = None
    # What this person may do. Carried so the console can hide what the backend
    # would refuse — a dispatcher shown a Billing tab that 403s has been told
    # their software is broken, when it is working exactly as intended. The
    # hiding is courtesy; ``require_role`` is the enforcement.
    role: FleetRole = FleetRole.OWNER

    @computed_field  # type: ignore[prop-decorator]
    @property
    def email_verified(self) -> bool:
        """The flag the dashboard actually branches on.

        Derived rather than stored so there is one source of truth, and exposed
        as a boolean because "when" is an audit detail the console has no use
        for — it only ever asks *whether*.
        """
        return self.email_verified_at is not None


class FleetAuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: FleetUserRead


class FleetKeyCreateRequest(BaseModel):
    """A developer mints a key for one of their environments or integrations."""

    label: str = Field(min_length=1, max_length=120)
    webhook_url: HttpUrl | None = None

    @field_validator("label")
    @classmethod
    def _trim_label(cls, value: str) -> str:
        return value.strip()


class FleetBrandingRead(BaseModel):
    """What a fleet's customers and staff see instead of ours."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    slug: str
    app_display_name: str | None = None
    logo_url: str | None = None
    primary_color: str | None = None
    support_phone: str | None = None


class FleetBrandingUpdate(BaseModel):
    """Every field optional — omitted ones are left alone."""

    app_display_name: str | None = Field(default=None, max_length=60)
    logo_url: str | None = Field(default=None, max_length=500)
    # A hex colour. Validated here rather than trusted, because it is
    # interpolated into a stylesheet the console serves: a value that is not a
    # colour is a value that can close a CSS declaration and open something else.
    primary_color: str | None = Field(
        default=None, pattern=r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$"
    )
    support_phone: str | None = Field(default=None, max_length=32)


class PublicBrandingRead(BaseModel):
    """Branding for a page that has no session yet.

    The console's sign-in screen and the public tracking page both need to wear
    a fleet's colours before anyone has authenticated. Deliberately thin: a
    display name, a logo, a colour, a support number — nothing about the
    fleet's operations, staff or customers, because this is readable by anyone
    who can guess a slug.
    """

    model_config = ConfigDict(from_attributes=True)

    slug: str
    display_name: str
    logo_url: str | None = None
    primary_color: str | None = None
    support_phone: str | None = None

    @classmethod
    def from_tenant(cls, tenant: object) -> PublicBrandingRead:
        """Built here rather than at each call site.

        ``display_name`` is not a column: it is ``app_display_name`` — what the
        fleet chose to be called — falling back to ``name``, what we filed them
        under. Two places deriving that independently is two places for one of
        them to show a customer the wrong name, so there is one.
        """
        return cls(
            slug=tenant.slug,
            display_name=tenant.app_display_name or tenant.name,
            logo_url=tenant.logo_url,
            primary_color=tenant.primary_color,
            support_phone=tenant.support_phone,
        )


# --- The board ------------------------------------------------------------


class BoardRider(BaseModel):
    """One dot on the board.

    Position comes from Redis and the rest from Postgres, so a rider whose fix
    has aged out simply is not here — the board's whole promise is that a dot
    means "there, now".
    """

    user_id: uuid.UUID
    name: str | None = None
    phone: str | None = None
    vehicle: str | None = None
    lat: float
    lng: float
    #: The job this rider is carrying, if any. Null means idle — which is the
    #: single most useful fact on the screen, because those are the riders a
    #: dispatcher can actually give work to.
    delivery_id: uuid.UUID | None = None


class BoardRead(BaseModel):
    """Everything the live board draws, in one request.

    One payload rather than two so the dots and the jobs can never disagree
    about which rider is on which job — two requests a second apart routinely
    do, and the resulting flicker reads as a bug in the product rather than in
    the fetch.
    """

    riders: list[BoardRider]
    jobs: list[AdminDeliveryRead]
    #: Whether live positions are available at all. False on a deployment
    #: running without Redis, where the job list is still perfectly good and the
    #: map simply has no dots — the console says so rather than showing an empty
    #: map as though every rider were offline.
    live_positions: bool = True


class WsTicketRead(BaseModel):
    """A one-shot credential for opening the board's socket."""

    ticket: str
    expires_in_s: int


# --- Job actions ----------------------------------------------------------


class JobBookRequest(DeliveryCreate):
    """Booking a job from the console, with one thing a sender's own booking
    never gets to specify: who takes it.

    Deliberately *not* a field on ``DeliveryCreate`` itself — that schema is
    shared with a consumer's own booking (``/deliveries``) and the Partner
    API, and letting either of those hand-pick a rider would let an outside
    caller reach straight past dispatch. Only the console, through this
    subclass, gets to name one.
    """

    rider_id: uuid.UUID | None = None


class JobBookResult(BaseModel):
    """What booking a job hands back.

    A requested rider who stopped being assignable between the picker
    loading and this request landing (went offline, took another job) is not
    a failure of the booking — the job still exists and is still poolable —
    so it comes back here as a reason rather than an error, and the console
    shows it next to a job that is simply PENDING like any other.
    """

    delivery: AdminDeliveryDetail
    rider_unavailable_reason: str | None = None


class JobAssign(BaseModel):
    """Drag a waiting job onto a named rider."""

    rider_id: uuid.UUID


class JobImportRequest(BaseModel):
    """A whole CSV, as text.

    Sent as JSON rather than a multipart upload because the console parses and
    previews the file in the browser first — by the time this is called the
    dispatcher has already seen what they are about to create, which is the only
    way a 200-row import is a reasonable thing to ask someone to confirm.
    """

    content: str = Field(min_length=1, max_length=2_000_000)


class JobImportResult(BaseModel):
    created: int
    delivery_ids: list[uuid.UUID]


class MarkPaidRequest(BaseModel):
    """The window the fleet has settled with this rider."""

    from_date: date
    to_date: date


class MarkPaidResult(BaseModel):
    shifts_marked: int


# --- Comms ----------------------------------------------------------------


class SenderIdRead(BaseModel):
    """Where a fleet's own brand name stands with the mobile networks.

    Surfaced because the answer is "about four weeks" (risk C3) and a fleet that
    discovers that in week one has had a bad first week. Carries the fallback
    that is being used meanwhile, so the page can say what recipients see *now*
    rather than only what they will eventually see.
    """

    model_config = ConfigDict(from_attributes=True)

    sender_id: str | None
    status: SenderIdStatus
    applied_at: datetime | None
    #: What texts actually go out as until approval lands.
    fallback_sender_id: str


class SenderIdUpdate(BaseModel):
    """Apply for a sender ID. Eleven characters, and the networks reject
    anything resembling a bank or a network — so the length is enforced here and
    the rest is a conversation with the operator."""

    sender_id: str = Field(min_length=3, max_length=11)


class FleetSessionRead(BaseModel):
    """One signed-in browser, as its owner sees it on the Team page.

    Carries a prefix and a coarse fingerprint, never anything replayable: the
    point is to let someone recognise *which* session is which — "Chrome on
    Windows, from an address ending 41" — so they can end the one they no
    longer trust.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    token_prefix: str
    created_at: datetime
    last_seen_at: datetime | None
    expires_at: datetime
    user_agent: str | None
    #: True for the session making this request, so the UI can label it "this
    #: device" and think twice before offering to end it.
    current: bool = False
