"""Dependencies for the platform-settings module."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.core.security import DbSession
from app.modules.platform.repository import PlatformSettingsRepository
from app.modules.platform.service import PlatformSettingsService


def get_platform_settings_service(
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> PlatformSettingsService:
    return PlatformSettingsService(PlatformSettingsRepository(session), settings)


PlatformSettingsServiceDep = Annotated[
    PlatformSettingsService, Depends(get_platform_settings_service)
]
