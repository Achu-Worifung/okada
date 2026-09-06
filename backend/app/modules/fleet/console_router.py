"""The fleet console's API.

A second router over services the admin console already uses — and that is the
whole point of it. ``modules/admin`` was written for *our* operators against a
single-operator database, and not one query in it mentions a tenant. Slice 3's
tenant filter means those same services now answer for exactly one fleet: the
one whose session made the request.

So this file is deliberately thin. It is a different door onto the same rooms,
with a different lock:

* the admin router opens with the shared ``X-Admin-Key`` and sees whichever
  tenant an operator has explicitly switched to;
* this one opens with a fleet operator's own session and sees only theirs, with
  no way to name another.

Where a route changes something, it also takes a role. Reads need only a
session, because a fleet's own data is not something to withhold from its own
staff; writes need at least a dispatcher, and anything that touches money,
credentials or people needs the owner.
"""
from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app.core.deps import PaginationDep
from app.core.exceptions import NotFoundError, ValidationError
from app.core.security import DbSession
from app.modules.admin.deps import (
    AdminServiceDep,
    ImpersonationServiceDep,
)
from app.modules.admin.router import AnnouncementServiceDep
from app.modules.admin.schemas import (
    AdminDeliveryDetail,
    AdminDeliveryPage,
    AdminDriverPage,
    AdminDriverRead,
    AdminModerationEvent,
    AdminOverview,
    AnnouncementCreate,
    AnnouncementRead,
    AnnouncementResult,
    AudienceSize,
    BanRequest,
)
from app.modules.billing.deps import BillingServiceDep
from app.modules.billing.instructions import PAYMENT_INSTRUCTIONS
from app.modules.billing.schemas import (
    BillingOverview,
    InvoiceRead,
    PaymentRead,
    PlanRead,
)
from app.modules.disputes.deps import DisputeServiceDep
from app.modules.disputes.schemas import (
    AdminDisputePage,
    AdminDisputeRead,
    DisputeResolve,
)
from app.modules.enums import (
    BillingMode,
    DeliveryStatus,
    DisputeStatus,
    FleetRole,
    UserRole,
)
from app.modules.fleet.csv_import import CsvImportError, parse_jobs
from app.modules.fleet.deps import (
    BoardServiceDep,
    CurrentFleetUser,
    EarningsServiceDep,
    JobExceptionServiceDep,
    MemberServiceDep,
    WsTicketStoreDep,
)
from app.modules.fleet.earnings import to_csv
from app.modules.fleet.job_exceptions import JobExceptions
from app.modules.fleet.members import MemberInvite, MemberRead, MemberRoleUpdate
from app.modules.fleet.roles import require_role
from app.modules.fleet.schemas import (
    BoardRead,
    FleetBrandingRead,
    FleetBrandingUpdate,
    JobAssign,
    JobBookRequest,
    JobBookResult,
    JobImportRequest,
    JobImportResult,
    MarkPaidRequest,
    MarkPaidResult,
    SenderIdRead,
    SenderIdUpdate,
    WsTicketRead,
)
from app.modules.metering.deps import MeteringServiceDep
from app.modules.notifications.announcements import AnnouncementTarget
from app.modules.places.router import PlaceServiceDep
from app.modules.places.schemas import PlaceSuggestionRead, ResolvedPlaceRead
from app.modules.regions.deps import RegionServiceDep
from app.modules.regions.schemas import AdminRegionRead, RegionCreate, RegionUpdate
from app.modules.riders.deps import (
    DeliveryServiceDep,
    OptionalOfferStoreDep,
    OptionalRiderLocationStoreDep,
)
from app.modules.tenant_settings.deps import (
    IntegrationsServiceDep,
    TenantSettingsServiceDep,
)
from app.modules.tenant_settings.integrations import (
    IntegrationsRead,
    IntegrationsUpdate,
)
from app.modules.tenant_settings.runtime import RuntimeSettingsDep
from app.modules.tenant_settings.schemas import (
    TenantSettingsChange,
    TenantSettingsRead,
    TenantSettingsUpdate,
)
from app.modules.tenants.deps import TenantServiceDep
from app.modules.tenants.impersonation_service import ImpersonationRead
from app.modules.tenants.models import Plan
from app.modules.users.router import UserServiceDep
from app.modules.verification.deps import VerificationServiceDep

# Every route needs a session; the dependency is declared once here rather than
# repeated, so a route added later cannot be left unguarded by omission.
router = APIRouter(
    prefix="/fleet",
    tags=["fleet console"],
    dependencies=[Depends(require_role(FleetRole.VIEWER))],
)

Dispatcher = Annotated[object, Depends(require_role(FleetRole.DISPATCHER))]
Owner = Annotated[object, Depends(require_role(FleetRole.OWNER))]


# --- Overview -------------------------------------------------------------


@router.get("/overview", response_model=AdminOverview)
async def overview(service: AdminServiceDep) -> AdminOverview:
    """Headline numbers for this fleet: jobs in flight, riders to review,
    disputes open."""
    return await service.overview()


# --- Jobs -----------------------------------------------------------------


@router.get("/jobs", response_model=AdminDeliveryPage)
async def list_jobs(
    service: AdminServiceDep,
    pagination: PaginationDep,
    status: Annotated[DeliveryStatus | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=120)] = None,
) -> AdminDeliveryPage:
    """This fleet's jobs, newest first — filter by status, or search addresses,
    recipient and the parties' names and phones."""
    return await service.list_deliveries(
        status=status, query=q, limit=pagination.limit, offset=pagination.offset
    )


# Declared before ``/jobs/{delivery_id}``: routes match in the order they are
# added, so a literal path registered after a parameterised one is read as a
# value for that parameter and never reached.
@router.get("/jobs/exceptions", response_model=JobExceptions)
async def job_exceptions(service: JobExceptionServiceDep) -> JobExceptions:
    """What needs a human: unassigned, late, stuck, failed.

    The buckets overlap deliberately. A job that is both late and stuck belongs
    in both lists; hiding it from one because it appears in the other is how
    something gets missed.
    """
    return await service.read()


@router.get("/jobs/{delivery_id}", response_model=AdminDeliveryDetail)
async def get_job(
    delivery_id: uuid.UUID, service: AdminServiceDep
) -> AdminDeliveryDetail:
    """One job opened up: fare breakdown, both parties, and its timeline.

    A job belonging to another fleet is not found rather than forbidden — the
    tenant filter has already removed it, and confirming it exists would be the
    leak.
    """
    return await service.get_delivery(delivery_id)


# --- Addresses ------------------------------------------------------------
#
# The public ``/places`` routes exist and are unauthenticated, which is right
# for the rider and sender apps and wrong here. Unauthenticated means no tenant,
# so a console booking through them would resolve under the founding fleet:
# Slice 6's cascade would read *its* saved places as step one, and the geocode
# cache row would be written to *its* tenant. One fleet paying to look up
# another's addresses, and seeing them suggested.
#
# So the console gets its own door onto the same ``PlaceService``. No new
# behaviour — the entire difference is that the request carries a session, and
# therefore a tenant.


@router.get("/places/autocomplete", response_model=list[PlaceSuggestionRead])
async def address_suggestions(
    service: PlaceServiceDep,
    q: Annotated[str, Query(max_length=120)] = "",
) -> list[PlaceSuggestionRead]:
    """Addresses matching what the dispatcher is typing.

    No caller-supplied bias point: a dispatcher is at a desk, not at the
    pickup, so their own coordinates would rank results around the office
    rather than around the job. The fleet's configured bias — which is the
    city it works in — is the right centre, and ``PlaceService`` already falls
    back to it.
    """
    return await service.autocomplete(q)


@router.get("/places/resolve", response_model=ResolvedPlaceRead)
async def resolve_address(
    service: PlaceServiceDep,
    place_id: Annotated[str, Query(min_length=1)],
) -> ResolvedPlaceRead:
    """Turn a chosen suggestion into the coordinates a job is booked against."""
    return await service.resolve(place_id)


# --- Riders ---------------------------------------------------------------


@router.get("/riders", response_model=AdminDriverPage)
async def list_riders(
    service: AdminServiceDep,
    pagination: PaginationDep,
    q: Annotated[str | None, Query(max_length=120)] = None,
) -> AdminDriverPage:
    """The roster, with each rider's verification state, documents, whether
    they are online, and what they have earned."""
    return await service.list_drivers(
        query=q, limit=pagination.limit, offset=pagination.offset
    )


# Before ``/riders/{user_id}``, for the same reason as ``/jobs/exceptions``.
@router.get("/riders/earnings")
async def rider_earnings(
    service: EarningsServiceDep,
    from_date: Annotated[date, Query(alias="from")],
    to_date: Annotated[date, Query(alias="to")],
    fmt: Annotated[Literal["json", "csv"], Query(alias="format")] = "json",
) -> Response:
    """What each rider earned in a window, and what is still unpaid.

    The report that replaced ``payouts``: no money moves through us, this is the
    fleet's own wage ledger. CSV as well as JSON because the fleet's accountant
    works in a spreadsheet, not in our console.
    """
    if to_date < from_date:
        raise ValidationError("The end of the range is before its start.")
    report = await service.report(from_date, to_date)
    if fmt == "csv":
        return Response(
            content=to_csv(report),
            media_type="text/csv",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="earnings-{from_date}-{to_date}.csv"'
                )
            },
        )
    return JSONResponse(content=jsonable_encoder(report))


@router.get("/riders/{user_id}", response_model=AdminDriverRead)
async def get_rider(user_id: uuid.UUID, service: AdminServiceDep) -> AdminDriverRead:
    return await service.get_driver(user_id)


@router.post("/riders/{user_id}/ban", response_model=AdminDriverRead)
async def ban_rider(
    user_id: uuid.UUID,
    payload: BanRequest,
    service: AdminServiceDep,
    user: CurrentFleetUser,
    _: Dispatcher,
) -> AdminDriverRead:
    """Stop a rider working for this fleet.

    Scoped to the fleet, not the platform: the same person may ride for someone
    else, and that is not ours to end.
    """
    return await service.ban_driver(
        user_id, reason=payload.reason, actor=str(user.id)
    )


@router.post("/riders/{user_id}/unban", response_model=AdminDriverRead)
async def unban_rider(
    user_id: uuid.UUID,
    service: AdminServiceDep,
    user: CurrentFleetUser,
    _: Dispatcher,
) -> AdminDriverRead:
    return await service.unban_driver(user_id, actor=str(user.id))


@router.get(
    "/riders/{user_id}/moderation", response_model=list[AdminModerationEvent]
)
async def rider_moderation(
    user_id: uuid.UUID, service: AdminServiceDep
) -> list[AdminModerationEvent]:
    """Every ban and unban on this rider, and who did it."""
    return await service.moderation_history(user_id)


# --- Disputes -------------------------------------------------------------


@router.get("/disputes", response_model=AdminDisputePage)
async def list_disputes(
    disputes: DisputeServiceDep,
    pagination: PaginationDep,
    status: Annotated[DisputeStatus | None, Query()] = None,
) -> AdminDisputePage:
    return await disputes.list_for_admin(
        status=status, limit=pagination.limit, offset=pagination.offset
    )


@router.get("/disputes/{dispute_id}", response_model=AdminDisputeRead)
async def get_dispute(
    dispute_id: uuid.UUID, disputes: DisputeServiceDep
) -> AdminDisputeRead:
    return await disputes.get_for_admin(dispute_id)


@router.post("/disputes/{dispute_id}/resolve", response_model=AdminDisputeRead)
async def resolve_dispute(
    dispute_id: uuid.UUID,
    payload: DisputeResolve,
    disputes: DisputeServiceDep,
    user: CurrentFleetUser,
    _: Dispatcher,
) -> AdminDisputeRead:
    return await disputes.resolve(dispute_id, payload, actor=str(user.id))


# --- Settings -------------------------------------------------------------


@router.get("/settings", response_model=TenantSettingsRead)
async def get_fleet_settings(
    service: TenantSettingsServiceDep,
) -> TenantSettingsRead:
    """This fleet's own rate card, dispatch tuning, service limits and
    verification policy.

    We do not set a price a Ghanaian customer pays — this is where the fleet
    does.
    """
    return await service.read()


@router.patch("/settings", response_model=TenantSettingsRead)
async def update_fleet_settings(
    payload: TenantSettingsUpdate,
    service: TenantSettingsServiceDep,
    user: CurrentFleetUser,
    _: Owner,
) -> TenantSettingsRead:
    """Owner-only: the rate card decides what this fleet's customers are
    charged, and every changed field is written to the audit log below."""
    return await service.update(payload, actor=str(user.id))


@router.get("/settings/history", response_model=list[TenantSettingsChange])
async def fleet_settings_history(
    service: TenantSettingsServiceDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[TenantSettingsChange]:
    """What changed, from what to what, and who did it — newest first.

    A settings edit has no commit behind it, so this is the only record of how
    a fleet came to be configured the way it is.
    """
    return [
        TenantSettingsChange.model_validate(c)
        for c in await service.history(limit=limit)
    ]


# --- Regions --------------------------------------------------------------


@router.get("/regions", response_model=list[AdminRegionRead])
async def list_regions(service: RegionServiceDep) -> list[AdminRegionRead]:
    """The areas this fleet covers, with each one's rider cap and fill level."""
    return await service.list_admin()


@router.post("/regions", response_model=AdminRegionRead, status_code=201)
async def create_region(
    payload: RegionCreate, service: RegionServiceDep, _: Owner
) -> AdminRegionRead:
    await service.create(payload)
    return next(r for r in await service.list_admin() if r.slug == payload.slug)


@router.patch("/regions/{region_id}", response_model=AdminRegionRead)
async def update_region(
    region_id: uuid.UUID,
    payload: RegionUpdate,
    service: RegionServiceDep,
    _: Owner,
) -> AdminRegionRead:
    await service.update(region_id, payload)
    return next(r for r in await service.list_admin() if r.id == region_id)


# --- Customer comms -------------------------------------------------------


@router.get("/announcements", response_model=list[AnnouncementRead])
async def list_announcements(
    service: AnnouncementServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[AnnouncementRead]:
    """What went out, to whom, and how many it reached. A send cannot be
    recalled, so this is the only way to answer "did that go?" afterwards."""
    return [
        AnnouncementRead.model_validate(a) for a in await service.recent(limit=limit)
    ]


@router.get("/announcements/audience", response_model=AudienceSize)
async def announcement_audience(
    service: AnnouncementServiceDep,
    target: Annotated[AnnouncementTarget, Query()] = AnnouncementTarget.ALL,
    region_id: Annotated[uuid.UUID | None, Query()] = None,
) -> AudienceSize:
    """How many people a broadcast would reach — the blast radius shown on the
    button, before the irreversible click."""
    return AudienceSize(recipients=await service.audience_size(target, region_id))


@router.post("/announcements", response_model=AnnouncementResult, status_code=201)
async def send_announcement(
    payload: AnnouncementCreate,
    service: AnnouncementServiceDep,
    _: Dispatcher,
) -> AnnouncementResult:
    """Send to this fleet's own people, under this fleet's sender ID.

    ``idempotency_key`` makes a retry safe: replaying a key that already sent
    returns the original record rather than pushing twice.
    """
    replayed = payload.idempotency_key is not None and (
        await service.find_by_key(payload.idempotency_key) is not None
    )
    record = await service.broadcast(
        title=payload.title,
        body=payload.body,
        target=payload.target,
        region_id=payload.region_id,
        idempotency_key=payload.idempotency_key,
    )
    return AnnouncementResult(
        **AnnouncementRead.model_validate(record).model_dump(), replayed=replayed
    )


# --- Branding -------------------------------------------------------------


@router.get("/branding", response_model=FleetBrandingRead)
async def get_branding(service: TenantServiceDep) -> FleetBrandingRead:
    return FleetBrandingRead.model_validate(await service.current())


@router.put("/branding", response_model=FleetBrandingRead)
async def update_branding(
    payload: FleetBrandingUpdate, service: TenantServiceDep, _: Owner
) -> FleetBrandingRead:
    """What this fleet's customers see: the name on the tracking page, the logo
    on it, and the colour the console wears.

    The cheapest, most visible thing we sell — it is what makes a small courier
    look like DHL to the person waiting for a parcel.
    """
    return FleetBrandingRead.model_validate(await service.update_branding(payload))


# --- The board ------------------------------------------------------------


@router.get("/board", response_model=BoardRead)
async def board(service: BoardServiceDep) -> BoardRead:
    """Every rider's position and every open job, in one payload.

    The screen that sells the product: a fleet owner watching their own riders
    move for the first time. One request rather than two so the dots and the
    jobs can never disagree about who is carrying what.
    """
    return await service.read()


@router.post("/ws-ticket", response_model=WsTicketRead, status_code=201)
async def mint_ws_ticket(
    tickets: WsTicketStoreDep, user: CurrentFleetUser
) -> WsTicketRead:
    """Trade this session for a one-minute, single-use socket credential.

    The session token must never reach a URL — see
    :mod:`app.modules.fleet.ws_tickets` for why.
    """
    ticket, ttl = await tickets.mint(user.tenant_id, user.id)
    return WsTicketRead(ticket=ticket, expires_in_s=ttl)


# --- Job actions ----------------------------------------------------------


async def _rider_unavailable_reason(
    rider_id: uuid.UUID,
    *,
    users: UserServiceDep,
    verification: VerificationServiceDep,
    locations: OptionalRiderLocationStoreDep,
    deliveries: DeliveryServiceDep,
) -> str | None:
    """None if this rider can be handed a job right now; otherwise why not.

    Re-checks exactly what the picker's own list is filtered to (online, not
    already carrying a job) plus the two gates that keep a rider off that list
    in the first place (banned, unverified) — the same defence-in-depth the
    offer-accept endpoint already applies, needed here for the same reason:
    time passes between the console loading the list and this request landing.
    """
    try:
        rider = await users.get(rider_id)
    except NotFoundError:
        return "That rider no longer exists."
    if rider.role is not UserRole.RIDER or rider.is_banned:
        return "That rider is no longer available."
    if not await verification.is_verified(rider_id):
        return "That rider's verification is no longer approved."
    if locations is not None and not await locations.is_available(rider_id):
        return "That rider has gone offline."
    if await deliveries.has_active_job(rider_id):
        return "That rider has already been given another job."
    return None


@router.post("/jobs", response_model=JobBookResult, status_code=201)
async def create_job(
    payload: JobBookRequest,
    deliveries: DeliveryServiceDep,
    admin: AdminServiceDep,
    users: UserServiceDep,
    verification: VerificationServiceDep,
    locations: OptionalRiderLocationStoreDep,
    user: CurrentFleetUser,
    _: Dispatcher,
) -> JobBookResult:
    """Book a job the fleet took by phone, WhatsApp or over the counter.

    Booked as the fleet's own service account — the same identity the Partner
    API books against (``FleetUser.user_id``). One identity for every job a
    fleet creates, however it arrived, is what makes the earnings and exception
    reports coherent instead of split across two senders.

    An optional ``rider_id`` skips the pool entirely and hands the job
    straight to a named rider, in the same request — for a dispatcher who
    already knows who should take it rather than waiting for the board. The
    job is created either way; a rider who stopped being assignable in the
    gap between the picker loading and this landing does not cost the booking,
    it just leaves the job PENDING with a reason attached.
    """
    sender = await users.get(user.user_id)
    delivery = await deliveries.create(sender, payload)

    reason: str | None = None
    if payload.rider_id is not None:
        reason = await _rider_unavailable_reason(
            payload.rider_id,
            users=users,
            verification=verification,
            locations=locations,
            deliveries=deliveries,
        )
        if reason is None:
            delivery = await deliveries.accept(delivery.id, payload.rider_id)

    detail = await admin.get_delivery(delivery.id)
    return JobBookResult(delivery=detail, rider_unavailable_reason=reason)


@router.post("/jobs/{delivery_id}/assign", response_model=AdminDeliveryDetail)
async def assign_job(
    delivery_id: uuid.UUID,
    payload: JobAssign,
    deliveries: DeliveryServiceDep,
    offers: OptionalOfferStoreDep,
    admin: AdminServiceDep,
    _: Dispatcher,
) -> AdminDeliveryDetail:
    """Give a waiting job to a named rider.

    Clears any offer already in flight *before* accepting, so the dispatch loop
    cannot land a second acceptance on a job a human has just placed by hand.
    Goes through ``DeliveryService.accept`` rather than setting ``rider_id``, so
    the event, the recipient's tracking text and the partner webhook all still
    happen.
    """
    if offers is not None:
        await offers.cleanup(delivery_id)
    delivery = await deliveries.accept(delivery_id, payload.rider_id)
    return await admin.get_delivery(delivery.id)


@router.post("/jobs/{delivery_id}/unassign", response_model=AdminDeliveryDetail)
async def unassign_job(
    delivery_id: uuid.UUID,
    deliveries: DeliveryServiceDep,
    offers: OptionalOfferStoreDep,
    admin: AdminServiceDep,
    _: Dispatcher,
) -> AdminDeliveryDetail:
    """Take a job back off its rider and return it to the pool.

    The bike broke down, the rider has gone quiet, someone better placed came
    free. The job keeps its id, its history and the recipient's tracking link —
    cancelling and re-booking would give the person waiting a new reference they
    have never seen.
    """
    delivery = await deliveries.unassign(delivery_id, offers=offers)
    return await admin.get_delivery(delivery.id)


@router.post("/jobs/{delivery_id}/redispatch", response_model=AdminDeliveryDetail)
async def redispatch_job(
    delivery_id: uuid.UUID,
    deliveries: DeliveryServiceDep,
    offers: OptionalOfferStoreDep,
    admin: AdminServiceDep,
    _: Dispatcher,
) -> AdminDeliveryDetail:
    """Put a job back out to the whole pool, forgetting who has already refused.

    Works on a job nobody has taken as well as one a rider is holding, and the
    first case is the important one: a job stuck in PENDING because everyone
    nearby declined is the biggest bucket on the exceptions strip, and this is
    the console's only remedy for it.
    """
    delivery = await deliveries.redispatch(delivery_id, offers=offers)
    return await admin.get_delivery(delivery.id)


@router.post("/jobs/{delivery_id}/cancel", response_model=AdminDeliveryDetail)
async def cancel_job(
    delivery_id: uuid.UUID,
    deliveries: DeliveryServiceDep,
    offers: OptionalOfferStoreDep,
    admin: AdminServiceDep,
    _: Dispatcher,
) -> AdminDeliveryDetail:
    """Kill a job that should not be delivered — a duplicate booking, a customer
    who called back, a package that never arrived at the pickup.

    Not the same call the sender's own cancel makes: that one is scoped to
    whoever booked, and a dispatcher is acting for the fleet, so it must reach a
    job however it arrived — console, rider app or partner key.

    An ``IN_TRANSIT`` job is refused, by the transition table rather than by a
    rule written out again here. A rider on the final leg is carrying the
    parcel; cancelling underneath them would leave a real package with no
    delivery to belong to, and the right answer there is to let the leg finish.
    """
    delivery = await deliveries.cancel_by_dispatcher(delivery_id, offers=offers)
    return await admin.get_delivery(delivery.id)


@router.post("/jobs/import", response_model=JobImportResult, status_code=201)
async def import_jobs(
    payload: JobImportRequest,
    deliveries: DeliveryServiceDep,
    users: UserServiceDep,
    user: CurrentFleetUser,
    _: Dispatcher,
) -> JobImportResult:
    """Create many jobs from a CSV.

    All-or-nothing: a file with a bad row imports nothing and says which row.
    A half-import cannot be recovered from safely — the dispatcher cannot tell
    which half went in, and the cautious response is to book everything twice,
    which means a real rider sent to a real address for a package already gone.
    """
    try:
        jobs = parse_jobs(payload.content)
    except CsvImportError as caught:
        raise ValidationError(
            "Nothing was imported. Fix these rows and upload again.",
            details={"errors": [e.model_dump() for e in caught.errors]},
        ) from caught
    sender = await users.get(user.user_id)
    created = [(await deliveries.create(sender, job)).id for job in jobs]
    return JobImportResult(created=len(created), delivery_ids=created)




# --- Earnings -------------------------------------------------------------




@router.post("/riders/{user_id}/earnings/mark-paid", response_model=MarkPaidResult)
async def mark_earnings_paid(
    user_id: uuid.UUID,
    payload: MarkPaidRequest,
    service: EarningsServiceDep,
    _: Owner,
) -> MarkPaidResult:
    """Record that this rider has been paid for the window.

    A tick-box on the fleet's own ledger. Shifts already marked are left alone
    rather than re-stamped, so running it twice does not rewrite the date they
    were actually paid.
    """
    if payload.to_date < payload.from_date:
        raise ValidationError("The end of the range is before its start.")
    marked = await service.mark_paid(user_id, payload.from_date, payload.to_date)
    return MarkPaidResult(shifts_marked=marked)


# --- People ---------------------------------------------------------------


@router.get("/members", response_model=list[MemberRead])
async def list_members(service: MemberServiceDep) -> list[MemberRead]:
    """Who can sign into this console. Readable by anyone in the fleet — the
    people you work with are not a secret from each other."""
    return [MemberRead.model_validate(m) for m in await service.list_members()]


@router.post("/members", response_model=MemberRead, status_code=201)
async def invite_member(
    payload: MemberInvite, service: MemberServiceDep, owner: Owner
) -> MemberRead:
    """Invite a dispatcher or a viewer. Owner-only."""
    account = await service.invite(payload, company=owner.company)
    return MemberRead.model_validate(account)


@router.patch("/members/{member_id}", response_model=MemberRead)
async def set_member_role(
    member_id: uuid.UUID,
    payload: MemberRoleUpdate,
    service: MemberServiceDep,
    owner: Owner,
) -> MemberRead:
    """Change what someone may do. Ends their sessions, so a demotion takes
    effect on their next request rather than next week."""
    member = await service.set_role(member_id, payload.role, acting_owner=owner)
    return MemberRead.model_validate(member)


@router.delete("/members/{member_id}", status_code=204)
async def remove_member(
    member_id: uuid.UUID, service: MemberServiceDep, owner: Owner
) -> None:
    """Remove someone from the fleet, signing them out everywhere.

    The revocation is the point, not a tidy-up: this is the case the whole
    session table exists for.
    """
    await service.remove(member_id, acting_owner=owner)


@router.get("/impersonations", response_model=list[ImpersonationRead])
async def our_visits(
    impersonations: ImpersonationServiceDep, tenants: TenantServiceDep
) -> list[ImpersonationRead]:
    """Every time we looked at this fleet's data, and the reason given.

    Visible to the customer, which is the difference between a support tool and
    a back door.
    """
    tenant = await tenants.current()
    return [
        ImpersonationRead.model_validate(r)
        for r in await impersonations.for_tenant(tenant.id)
    ]


# --- Integrations and comms -----------------------------------------------


@router.get("/integrations", response_model=IntegrationsRead)
async def get_integrations(service: IntegrationsServiceDep, _: Owner) -> IntegrationsRead:
    """Which provider accounts this fleet is running on — theirs or ours.

    Owner-only even to read: the masks are harmless, but the ``*_set`` flags say
    exactly which of a company's provider accounts we hold keys to, and that is
    not a fact for every viewer with a console login.
    """
    return await service.read()


@router.put("/integrations", response_model=IntegrationsRead)
async def update_integrations(
    payload: IntegrationsUpdate,
    service: IntegrationsServiceDep,
    user: CurrentFleetUser,
    _: Owner,
) -> IntegrationsRead:
    """Paste your own SMS or maps credentials, or clear them to use ours.

    Write-only: what comes back is a masked stub, never the value. Send an empty
    string to clear a key — omitting it means "leave alone", which is what every
    unrelated edit sends and so cannot also mean "remove".
    """
    return await service.update(payload, actor=str(user.id))


@router.get("/comms/sender-id", response_model=SenderIdRead)
async def get_sender_id(
    tenants: TenantServiceDep, settings: RuntimeSettingsDep
) -> SenderIdRead:
    """The fleet's own brand name on their texts, and how far along it is."""
    tenant = await tenants.current()
    return SenderIdRead(
        sender_id=tenant.sms_sender_id,
        status=tenant.sms_sender_id_status,
        applied_at=tenant.sms_sender_id_applied_at,
        fallback_sender_id=settings.arkesel_sender_id,
    )


@router.put("/comms/sender-id", response_model=SenderIdRead)
async def apply_for_sender_id(
    payload: SenderIdUpdate,
    tenants: TenantServiceDep,
    settings: RuntimeSettingsDep,
    _: Owner,
) -> SenderIdRead:
    """Start the approval for a sender ID.

    Records the application and its date; the networks take roughly four weeks
    and nothing here can hurry them. Until it clears, texts keep going out under
    the generic ID rather than not going out at all.
    """
    tenant = await tenants.apply_for_sender_id(payload.sender_id)
    return SenderIdRead(
        sender_id=tenant.sms_sender_id,
        status=tenant.sms_sender_id_status,
        applied_at=tenant.sms_sender_id_applied_at,
        fallback_sender_id=settings.arkesel_sender_id,
    )


# --- Billing --------------------------------------------------------------


@router.get("/billing", response_model=BillingOverview)
async def billing_overview(
    billing: BillingServiceDep,
    tenants: TenantServiceDep,
    metering: MeteringServiceDep,
    session: DbSession,
    _: Owner,
) -> BillingOverview:
    """What this fleet is on, what it owes, and how to pay it.

    In cedis, VAT-inclusive, with the three Ghanaian tax lines itemised — and
    with the bank details on the page, because on the rail we ship there is
    nothing to click. A `RESELLER` tenant is billed by nobody here and gets no
    invoice at all.
    """
    tenant = await tenants.current()
    plan = (
        await session.get(Plan, tenant.plan_id) if tenant.plan_id else None
    )
    spend = await metering.spend_this_month()

    current = None
    if tenant.billing_mode is not BillingMode.RESELLER:
        invoices = await billing.list_invoices(limit=1)
        if invoices:
            current = await billing.to_read(invoices[0])

    return BillingOverview(
        billing_mode=tenant.billing_mode,
        tenant_status=tenant.status,
        plan=PlanRead.model_validate(plan) if plan else None,
        current=current,
        provider_spend_minor=spend.spent_minor,
        provider_budget_minor=spend.budget_minor,
        payment_instructions=(
            None
            if tenant.billing_mode is BillingMode.RESELLER
            else PAYMENT_INSTRUCTIONS
        ),
    )


@router.get("/billing/invoices", response_model=list[InvoiceRead])
async def list_invoices(billing: BillingServiceDep, _: Owner) -> list[InvoiceRead]:
    return [await billing.to_read(i) for i in await billing.list_invoices()]


@router.get("/billing/invoices/{invoice_id}", response_model=InvoiceRead)
async def get_invoice(
    invoice_id: uuid.UUID, billing: BillingServiceDep, _: Owner
) -> InvoiceRead:
    """One invoice. Another fleet's is not found rather than forbidden."""
    return await billing.to_read(await billing.get(invoice_id))


@router.get(
    "/billing/invoices/{invoice_id}/payments", response_model=list[PaymentRead]
)
async def invoice_payments(
    invoice_id: uuid.UUID, billing: BillingServiceDep, _: Owner
) -> list[PaymentRead]:
    """What has been received against it, and under what reference.

    A fleet that transferred money and has not seen the invoice close needs to
    see whether we recorded it — that question, asked by email, is most of what
    manual collection costs.
    """
    await billing.get(invoice_id)  # 404s if it is not this fleet's
    return [
        PaymentRead.model_validate(p) for p in await billing.payments_for(invoice_id)
    ]
