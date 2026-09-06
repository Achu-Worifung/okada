"""Dependencies for the metering module."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.core.security import DbSession
from app.modules.metering.service import MeteringService


def get_metering_service(session: DbSession) -> MeteringService:
    return MeteringService(session)


MeteringServiceDep = Annotated[MeteringService, Depends(get_metering_service)]
