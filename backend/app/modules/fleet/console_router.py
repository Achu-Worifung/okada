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
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.deps import PaginationDep
from app.modules.admin.deps import AdminServiceDep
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
from app.modules.disputes.deps import DisputeServiceDep
from app.modules.disputes.schemas import (
    AdminDisputePage,
    AdminDisputeRead,
    DisputeResolve,
)
from app.modules.enums import DeliveryStatus, DisputeStatus, FleetRole
from app.modules.fleet.deps import CurrentFleetUser
from app.modules.fleet.roles import require_role
from app.modules.fleet.schemas import FleetBrandingRead, FleetBrandingUpdate
from app.modules.notifications.announcements import AnnouncementTarget
from app.modules.regions.deps import RegionServiceDep
from app.modules.regions.schemas import AdminRegionRead, RegionCreate, RegionUpdate
from app.modules.tenant_settings.deps import TenantSettingsServiceDep
from app.modules.tenant_settings.schemas import (
    TenantSettingsChange,
    TenantSettingsRead,
    TenantSettingsUpdate,
)
from app.modules.tenants.deps import TenantServiceDep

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
