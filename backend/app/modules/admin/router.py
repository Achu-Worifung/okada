"""HTTP routes for the admin console — the operations dashboard.

Every route is guarded by the shared ``X-Admin-Key`` secret (:data:`AdminGuard`).
Document *review* and file serving delegate to the verification module so the
console reuses that single source of truth rather than re-implementing it.
"""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from app.core.deps import PaginationDep
from app.core.security import DbSession
from app.modules.admin.deps import (
    AdminServiceDep,
    ImpersonationServiceDep,
    TenantProvisioningServiceDep,
    bind_impersonated_tenant,
)
from app.modules.admin.schemas import (
    AdminDeliveryDetail,
    AdminDeliveryPage,
    AdminDriverDocument,
    AdminDriverPage,
    AdminDriverRead,
    AdminModerationEvent,
    AdminOverview,
    AdminUserDetail,
    AdminUserPage,
    AnnouncementCreate,
    AnnouncementRead,
    AnnouncementResult,
    AudienceSize,
    BanRequest,
    DocumentReviewRequest,
)
from app.modules.billing.admin_schemas import RecordPaymentRequest
from app.modules.billing.deps import BillingServiceDep
from app.modules.billing.schemas import InvoiceRead
from app.modules.disputes.deps import DisputeServiceDep
from app.modules.disputes.schemas import (
    AdminDisputePage,
    AdminDisputeRead,
    DisputeResolve,
)
from app.modules.enums import DeliveryStatus, DisputeStatus
from app.modules.notifications.announcements import (
    AnnouncementService,
    AnnouncementTarget,
)
from app.modules.notifications.fcm import get_firebase_sender
from app.modules.regions.deps import RegionServiceDep
from app.modules.regions.schemas import AdminRegionRead, RegionCreate, RegionUpdate
from app.modules.tenant_settings.deps import TenantSettingsServiceDep
from app.modules.tenant_settings.schemas import (
    TenantSettingsChange,
    TenantSettingsRead,
    TenantSettingsUpdate,
)
from app.modules.tenants.impersonation_service import (
    ImpersonationRead,
    ImpersonationStart,
    TenantSummary,
)
from app.modules.tenants.provisioning import (
    ProvisionedTenantRead,
    TenantDetailRead,
    TenantProvisionRequest,
    TenantUpdateRequest,
)
from app.modules.verification.deps import (
    AdminActorDep,
    AdminGuard,
    VerificationServiceDep,
)
from app.modules.verification.router import _sniff_media_type

# The impersonation binding runs on *every* admin route, not only the ones
# that read fleet data — a route added later must not quietly be the one
# that still answers about the founding tenant while its neighbours do not.
router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[AdminGuard, Depends(bind_impersonated_tenant)],
)


def get_announcement_service(session: DbSession) -> AnnouncementService:
    return AnnouncementService(session, get_firebase_sender())


AnnouncementServiceDep = Annotated[
    AnnouncementService, Depends(get_announcement_service)
]


@router.get("/overview", response_model=AdminOverview)
async def overview(service: AdminServiceDep) -> AdminOverview:
    """Headline platform metrics for the dashboard landing view."""
    return await service.overview()


# --- Live orders ----------------------------------------------------------


@router.get("/deliveries", response_model=AdminDeliveryPage)
async def list_deliveries(
    service: AdminServiceDep,
    pagination: PaginationDep,
    status: Annotated[DeliveryStatus | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=120)] = None,
) -> AdminDeliveryPage:
    """Every order on the platform, newest first — filter by status or search
    across addresses, recipient and the two parties' names/phones."""
    return await service.list_deliveries(
        status=status, query=q, limit=pagination.limit, offset=pagination.offset
    )


@router.get("/deliveries/{delivery_id}", response_model=AdminDeliveryDetail)
async def get_delivery(
    delivery_id: uuid.UUID, service: AdminServiceDep
) -> AdminDeliveryDetail:
    """One order opened up: fare breakdown, parties and its status timeline."""
    return await service.get_delivery(delivery_id)


# --- Drivers --------------------------------------------------------------


@router.get("/drivers", response_model=AdminDriverPage)
async def list_drivers(
    service: AdminServiceDep,
    pagination: PaginationDep,
    q: Annotated[str | None, Query(max_length=120)] = None,
) -> AdminDriverPage:
    """The driver roster with each one's verification state, documents,
    online status and lifetime earnings."""
    return await service.list_drivers(
        query=q, limit=pagination.limit, offset=pagination.offset
    )


@router.get("/drivers/{user_id}", response_model=AdminDriverRead)
async def get_driver(user_id: uuid.UUID, service: AdminServiceDep) -> AdminDriverRead:
    return await service.get_driver(user_id)


@router.post("/drivers/{user_id}/ban", response_model=AdminDriverRead)
async def ban_driver(
    user_id: uuid.UUID,
    payload: BanRequest,
    service: AdminServiceDep,
    actor: AdminActorDep,
) -> AdminDriverRead:
    """Ban a rider from working — they're knocked offline and can no longer go
    online or accept offers until unbanned. The action is written to the
    permanent moderation log, attributed to the acting admin."""
    return await service.ban_driver(user_id, reason=payload.reason, actor=actor)


@router.post("/drivers/{user_id}/unban", response_model=AdminDriverRead)
async def unban_driver(
    user_id: uuid.UUID, service: AdminServiceDep, actor: AdminActorDep
) -> AdminDriverRead:
    """Lift a rider's ban so they can work again."""
    return await service.unban_driver(user_id, actor=actor)


@router.get(
    "/drivers/{user_id}/moderation", response_model=list[AdminModerationEvent]
)
async def driver_moderation_history(
    user_id: uuid.UUID,
    service: AdminServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[AdminModerationEvent]:
    """The driver's ban/unban history, newest first — the permanent record of
    every moderation decision, which unbanning never erases."""
    return await service.moderation_history(user_id, limit=limit)


# --- Users ----------------------------------------------------------------


@router.get("/users", response_model=AdminUserPage)
async def list_users(
    service: AdminServiceDep,
    pagination: PaginationDep,
    q: Annotated[str | None, Query(max_length=120)] = None,
    banned: Annotated[bool | None, Query()] = None,
) -> AdminUserPage:
    """The customer roster with each one's order history at a glance — how much
    they've ordered and spent, how often they cancel, and whether they're
    suspended. Search by name or phone; filter to suspended accounts with
    ``banned``."""
    return await service.list_users(
        query=q, banned=banned, limit=pagination.limit, offset=pagination.offset
    )


@router.get("/users/{user_id}", response_model=AdminUserDetail)
async def get_user(user_id: uuid.UUID, service: AdminServiceDep) -> AdminUserDetail:
    """One customer opened up: their recent orders, saved payment methods
    (masked) and registered devices."""
    return await service.get_user(user_id)


@router.post("/users/{user_id}/ban", response_model=AdminUserDetail)
async def ban_user(
    user_id: uuid.UUID,
    payload: BanRequest,
    service: AdminServiceDep,
    actor: AdminActorDep,
) -> AdminUserDetail:
    """Suspend a customer — they can no longer sign in or place an order until
    reinstated. Written to the permanent moderation log, attributed to the
    acting admin."""
    return await service.ban_user(user_id, reason=payload.reason, actor=actor)


@router.post("/users/{user_id}/unban", response_model=AdminUserDetail)
async def unban_user(
    user_id: uuid.UUID, service: AdminServiceDep, actor: AdminActorDep
) -> AdminUserDetail:
    """Lift a customer's suspension."""
    return await service.unban_user(user_id, actor=actor)


@router.get("/users/{user_id}/moderation", response_model=list[AdminModerationEvent])
async def user_moderation_history(
    user_id: uuid.UUID,
    service: AdminServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[AdminModerationEvent]:
    """The customer's suspension history, newest first — the permanent record,
    which reinstating never erases."""
    return await service.user_moderation_history(user_id, limit=limit)


# --- Disputes -------------------------------------------------------------


@router.get("/disputes", response_model=AdminDisputePage)
async def list_disputes(
    disputes: DisputeServiceDep,
    pagination: PaginationDep,
    status: Annotated[DisputeStatus | None, Query()] = None,
) -> AdminDisputePage:
    """Every rider dispute, newest first — filter by review status. The page
    carries an ``open_total`` across the platform for the review badge."""
    return await disputes.list_for_admin(
        status=status, limit=pagination.limit, offset=pagination.offset
    )


@router.get("/disputes/{dispute_id}", response_model=AdminDisputeRead)
async def get_dispute(
    dispute_id: uuid.UUID, disputes: DisputeServiceDep
) -> AdminDisputeRead:
    """One dispute with both parties and the order it's about."""
    return await disputes.get_for_admin(dispute_id)


@router.post("/disputes/{dispute_id}/resolve", response_model=AdminDisputeRead)
async def resolve_dispute(
    dispute_id: uuid.UUID,
    payload: DisputeResolve,
    disputes: DisputeServiceDep,
    admin: AdminServiceDep,
    actor: AdminActorDep,
) -> AdminDisputeRead:
    """Advance or close a dispute, optionally banning the rider in the same step.

    Setting ``ban_rider`` bans the disputed rider (the "this is valid, remove
    them" action) as part of resolving — both changes commit together."""
    dispute = await disputes.resolve(dispute_id, payload, actor=actor)
    if payload.ban_rider:
        await admin.ban_driver(
            dispute.rider_id,
            reason=payload.ban_reason or f"Dispute {dispute_id}: {payload.note or ''}".strip(),
            actor=actor,
        )
    return await disputes.get_for_admin(dispute_id)


# --- Platform settings ----------------------------------------------------


@router.get("/settings", response_model=TenantSettingsRead)
async def get_settings(service: TenantSettingsServiceDep) -> TenantSettingsRead:
    """Every operator-tunable knob: pricing, dispatch, location search, rider
    limits, verification and the hourly-pay incentive.

    These are stored, not environment variables. The env seeds each one the
    first time this is read and is ignored afterwards."""
    return await service.read()


@router.patch("/settings", response_model=TenantSettingsRead)
async def update_settings(
    payload: TenantSettingsUpdate,
    service: TenantSettingsServiceDep,
    actor: AdminActorDep,
) -> TenantSettingsRead:
    """Change any subset of the platform settings — omitted fields are left alone.

    Every change takes effect on the next request platform-wide, with no
    redeploy, and every changed field is written to the audit log."""
    return await service.update(payload, actor=actor)


@router.get("/settings/history", response_model=list[TenantSettingsChange])
async def settings_history(
    service: TenantSettingsServiceDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[TenantSettingsChange]:
    """What changed, from what to what, and when — newest first.

    A settings edit has no commit and no diff behind it, so this is the only
    record of how the platform came to be configured the way it is."""
    return [
        TenantSettingsChange.model_validate(c)
        for c in await service.recent_changes(limit=limit)
    ]


# --- Regions --------------------------------------------------------------


@router.get("/regions", response_model=list[AdminRegionRead])
async def list_regions(service: RegionServiceDep) -> list[AdminRegionRead]:
    """Every service area (active or not) with its rider cap and fill level."""
    return await service.list_admin()


@router.post("/regions", response_model=AdminRegionRead, status_code=201)
async def create_region(
    payload: RegionCreate, service: RegionServiceDep
) -> AdminRegionRead:
    """Open a new service area riders can sign up to."""
    await service.create(payload)
    return next(r for r in await service.list_admin() if r.slug == payload.slug)


@router.patch("/regions/{region_id}", response_model=AdminRegionRead)
async def update_region(
    region_id: uuid.UUID, payload: RegionUpdate, service: RegionServiceDep
) -> AdminRegionRead:
    """Change a region's name, rider cap, or active state."""
    await service.update(region_id, payload)
    return next(r for r in await service.list_admin() if r.id == region_id)


# --- Broadcast notifications ---------------------------------------------


@router.get("/notifications", response_model=list[AnnouncementRead])
async def list_notifications(
    service: AnnouncementServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[AnnouncementRead]:
    """The broadcast log, newest first — what was sent, to whom, and how many
    people it reached. A send can't be recalled, so this is the only way to
    answer "did that go out?" after a request times out."""
    return [
        AnnouncementRead.model_validate(a) for a in await service.recent(limit=limit)
    ]


@router.get("/notifications/audience", response_model=AudienceSize)
async def notification_audience(
    service: AnnouncementServiceDep,
    target: Annotated[AnnouncementTarget, Query()] = AnnouncementTarget.ALL,
    region_id: Annotated[uuid.UUID | None, Query()] = None,
) -> AudienceSize:
    """How many people a target would reach. Lets the console show the blast
    radius on the button *before* the irreversible click."""
    return AudienceSize(recipients=await service.audience_size(target, region_id))


@router.post("/notifications", response_model=AnnouncementResult, status_code=201)
async def broadcast_notification(
    payload: AnnouncementCreate, service: AnnouncementServiceDep
) -> AnnouncementResult:
    """Send a notification (title + body) to a chosen audience — everyone, all
    senders, all riders, or the riders of one region. Delivered to each
    recipient's in-app inbox and pushed when FCM is configured.

    Pass ``idempotency_key`` to make a retry safe: replaying a key that already
    sent returns the original record untouched instead of pushing twice."""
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


@router.post(
    "/drivers/documents/{document_id}/review", response_model=AdminDriverDocument
)
async def review_document(
    document_id: uuid.UUID,
    payload: DocumentReviewRequest,
    verification: VerificationServiceDep,
) -> AdminDriverDocument:
    """Approve or reject one of a driver's submitted documents."""
    document = await verification.review(
        document_id, payload.status, payload.note, payload.expires_at
    )
    return AdminDriverDocument.model_validate(document)


@router.get("/drivers/documents/{document_id}/file")
async def download_document(
    document_id: uuid.UUID, verification: VerificationServiceDep
) -> Response:
    """Serve a driver's document image/PDF for review."""
    data = await verification.load_file(document_id, user_id=None)
    return Response(content=data, media_type=_sniff_media_type(data))


# --- Provisioning -------------------------------------------------------------


@router.post("/tenants", response_model=ProvisionedTenantRead, status_code=201)
async def provision_tenant(
    payload: TenantProvisionRequest,
    provisioning: TenantProvisioningServiceDep,
) -> ProvisionedTenantRead:
    """Stand a new fleet up: the tenant, its service account and its owner.

    The one write path that creates a tenant — before it, a fleet went live by
    hand-editing the database. The owner's temporary password is in the
    response **once**; it is not stored readably and no endpoint returns it
    again, so it has to be captured here and handed to the customer.

    Runs on the founding tenant's binding like every admin route, then rebinds
    the unit of work to the new fleet before writing its scoped rows — see
    :mod:`app.modules.tenants.provisioning`.
    """
    return await provisioning.provision(payload)


@router.get("/tenants/{tenant_id}", response_model=TenantDetailRead)
async def get_tenant(
    tenant_id: uuid.UUID,
    provisioning: TenantProvisioningServiceDep,
) -> TenantDetailRead:
    """One fleet's full record — the detail behind the thin roster row, for
    the console screen that edits it."""
    return await provisioning.get_detail(tenant_id)


@router.patch("/tenants/{tenant_id}", response_model=TenantDetailRead)
async def update_tenant(
    tenant_id: uuid.UUID,
    payload: TenantUpdateRequest,
    provisioning: TenantProvisioningServiceDep,
) -> TenantDetailRead:
    """Change what an operator can about a fleet after it exists: its name,
    its plan, its life-cycle status, and the compliance paper trail. Never
    its slug — see :class:`~app.modules.tenants.provisioning.TenantUpdateRequest`."""
    return await provisioning.update(tenant_id, payload)


# --- Impersonation --------------------------------------------------------


@router.get("/tenants", response_model=list[TenantSummary])
async def list_tenants(
    impersonations: ImpersonationServiceDep,
    actor: AdminActorDep,
    q: Annotated[str | None, Query(max_length=120)] = None,
) -> list[TenantSummary]:
    """Every fleet on the platform, for our own operations console.

    Impersonation could be *started* for a tenant id since Slice 5, and nothing
    listed them — so the console could switch between fleets only if you already
    knew a UUID. A switcher with no list is not a switcher.

    Needs no impersonation session, and could not: you cannot ask somebody to
    switch before showing them what there is to switch into. It carries only
    what identifies a fleet, and the flag saying which one this key is currently
    inside. Everything about their operation still goes through the switch, on
    the record.
    """
    return await impersonations.list_tenants(actor, q)


@router.post(
    "/tenants/{tenant_id}/impersonate",
    response_model=ImpersonationRead,
    status_code=201,
)
async def start_impersonation(
    tenant_id: uuid.UUID,
    payload: ImpersonationStart,
    impersonations: ImpersonationServiceDep,
    actor: AdminActorDep,
) -> ImpersonationRead:
    """Begin reading one fleet's data, on the record.

    The one code path in the system that deliberately crosses tenants, which is
    exactly why it is the most explicit. Send ``X-Tenant: {tenant_id}`` on admin
    requests afterwards; the header does nothing without this row, and this row
    expires on its own.
    """
    record = await impersonations.start(
        tenant_id, actor=actor, reason=payload.reason
    )
    return ImpersonationRead.model_validate(record)


@router.delete("/impersonate", status_code=204)
async def end_impersonation(
    impersonations: ImpersonationServiceDep, actor: AdminActorDep
) -> None:
    """Stop looking now, rather than waiting out the clock."""
    await impersonations.end(actor)


@router.get(
    "/tenants/{tenant_id}/impersonations", response_model=list[ImpersonationRead]
)
async def list_impersonations(
    tenant_id: uuid.UUID, impersonations: ImpersonationServiceDep
) -> list[ImpersonationRead]:
    """Every time we looked at this fleet, and why."""
    return [
        ImpersonationRead.model_validate(r)
        for r in await impersonations.for_tenant(tenant_id)
    ]


# --- Recording money that landed -------------------------------------------


@router.post(
    "/billing/invoices/{invoice_id}/payments",
    response_model=InvoiceRead,
    status_code=201,
)
async def record_payment(
    invoice_id: uuid.UUID,
    payload: RecordPaymentRequest,
    billing: BillingServiceDep,
    actor: AdminActorDep,
) -> InvoiceRead:
    """Record a transfer that has arrived.

    The manual half of how we get paid, and deliberately manual: collection by
    bank transfer is what lets us invoice a Ghanaian fleet without a local
    entity, a PSP or a card that their bank keeps re-blocking (risk B1). At this
    number of tenants it is a five-minute job and should not pretend to be more.

    An invoice belongs to a fleet, so reaching one means being bound to that
    fleet — which for anybody but the founding tenant means ``X-Tenant`` **and**
    a live impersonation session, on the record. Without the session the header
    does nothing and the invoice is simply not found, which is the same answer
    a made-up id gets.
    """
    invoice = await billing.record_payment(
        invoice_id,
        amount_minor=payload.amount_minor,
        rail=payload.rail,
        reference=payload.reference,
        wht_amount_minor=payload.wht_amount_minor,
        wht_certificate_ref=payload.wht_certificate_ref,
        recorded_by=actor,
    )
    return await billing.to_read(invoice)
