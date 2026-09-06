"""Dependencies for the platform-settings module."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.core.security import DbSession
from app.modules.tenant_settings.integrations import IntegrationsService
from app.modules.tenant_settings.repository import TenantSettingsRepository
from app.modules.tenant_settings.service import TenantSettingsService


def get_tenant_settings_service(
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TenantSettingsService:
    return TenantSettingsService(TenantSettingsRepository(session), settings)


TenantSettingsServiceDep = Annotated[
    TenantSettingsService, Depends(get_tenant_settings_service)
]


def get_integrations_service(session: DbSession) -> IntegrationsService:
    return IntegrationsService(TenantSettingsRepository(session))


IntegrationsServiceDep = Annotated[
    IntegrationsService, Depends(get_integrations_service)
]
