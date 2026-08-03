"""Dependencies for the regions module."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.core.security import DbSession
from app.modules.regions.repository import RegionRepository
from app.modules.regions.service import RegionService
from app.modules.riders.repository import RiderRepository


def get_region_service(
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> RegionService:
    return RegionService(
        RegionRepository(session),
        RiderRepository(session),
        settings,
    )


RegionServiceDep = Annotated[RegionService, Depends(get_region_service)]
