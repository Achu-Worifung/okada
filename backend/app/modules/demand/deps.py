"""FastAPI dependencies for the demand module."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.core.security import DbSession
from app.modules.demand.repository import DemandCellRepository
from app.modules.demand.service import DemandQueryService


def get_demand_query_service(session: DbSession) -> DemandQueryService:
    return DemandQueryService(DemandCellRepository(session))


DemandQueryServiceDep = Annotated[
    DemandQueryService, Depends(get_demand_query_service)
]
