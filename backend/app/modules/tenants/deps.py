"""Dependencies for the tenants module."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.core.security import DbSession
from app.modules.tenants.repository import TenantRepository
from app.modules.tenants.service import TenantService


def get_tenant_service(session: DbSession) -> TenantService:
    return TenantService(TenantRepository(session))


TenantServiceDep = Annotated[TenantService, Depends(get_tenant_service)]
