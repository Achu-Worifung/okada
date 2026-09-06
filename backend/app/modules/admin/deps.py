"""Dependencies for the admin console."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import Depends, Header

from app.core.config import Settings, get_settings
from app.core.security import DbSession
from app.core.tenancy import DEFAULT_TENANT_ID, bind_tenant
from app.modules.admin.repository import AdminRepository
from app.modules.admin.service import AdminService
from app.modules.api_keys.deps import get_api_key_service
from app.modules.api_keys.service import ApiKeyService
from app.modules.email.deps import EmailVerificationServiceDep
from app.modules.fleet.repository import FleetUserRepository
from app.modules.tenants.impersonation_service import ImpersonationService
from app.modules.tenants.provisioning import TenantProvisioningService
from app.modules.tenants.repository import PlanRepository, TenantRepository
from app.modules.verification.deps import AdminActorDep


def get_admin_service(session: DbSession) -> AdminService:
    return AdminService(AdminRepository(session))


AdminServiceDep = Annotated[AdminService, Depends(get_admin_service)]


def get_tenant_provisioning_service(
    session: DbSession,
    api_keys: Annotated[ApiKeyService, Depends(get_api_key_service)],
    verifications: EmailVerificationServiceDep,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TenantProvisioningService:
    return TenantProvisioningService(
        session=session,
        tenants=TenantRepository(session),
        plans=PlanRepository(session),
        accounts=FleetUserRepository(session),
        api_keys=api_keys,
        verifications=verifications,
        settings=settings,
    )


TenantProvisioningServiceDep = Annotated[
    TenantProvisioningService, Depends(get_tenant_provisioning_service)
]


def get_impersonation_service(session: DbSession) -> ImpersonationService:
    return ImpersonationService(session)


ImpersonationServiceDep = Annotated[
    ImpersonationService, Depends(get_impersonation_service)
]


async def bind_impersonated_tenant(
    actor: AdminActorDep,
    impersonations: ImpersonationServiceDep,
    x_tenant: Annotated[str | None, Header(alias="X-Tenant")] = None,
) -> None:
    """Point this admin request at another fleet — but only with a live switch.

    Slice 3 left the admin surface bound to the founding tenant, which is right
    for a single-fleet deployment and useless once there are two: every question
    would be answered about the wrong company.

    The header is not the authority. It names a fleet; the row in
    ``impersonation_sessions`` decides whether this key may currently read it.
    Without one the header does nothing at all — not an error, because an error
    would confirm the fleet exists to anyone holding the shared admin key and
    guessing ids.

    Binds the founding tenant explicitly in that case rather than letting the
    request fall through to the context default. Whichever fleet this request
    reads, it says so out loud: an admin surface whose tenant is whatever
    happened to be set last is one bad assumption away from answering about the
    wrong company.
    """
    bind_tenant(DEFAULT_TENANT_ID)
    if not x_tenant:
        return
    try:
        tenant_id = uuid.UUID(x_tenant)
    except ValueError:
        return
    if await impersonations.active_tenant(actor, tenant_id):
        bind_tenant(tenant_id)
