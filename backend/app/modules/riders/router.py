"""HTTP routes for the riders module (stub)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.security import CurrentUserId, DbSession
from app.modules.riders.repository import RiderRepository
from app.modules.riders.schemas import RiderOnlineUpdate, RiderRead
from app.modules.riders.service import RiderService

router = APIRouter(prefix="/riders", tags=["riders"])


def get_rider_service(session: DbSession) -> RiderService:
    return RiderService(RiderRepository(session))


RiderServiceDep = Annotated[RiderService, Depends(get_rider_service)]


@router.get("/me", response_model=RiderRead)
async def read_rider(user_id: CurrentUserId, service: RiderServiceDep) -> RiderRead:
    rider = await service.get_or_create(user_id)
    return RiderRead.model_validate(rider)


@router.post("/online", response_model=RiderRead)
async def set_online(
    payload: RiderOnlineUpdate, user_id: CurrentUserId, service: RiderServiceDep
) -> RiderRead:
    rider = await service.set_online(user_id, payload)
    return RiderRead.model_validate(rider)
