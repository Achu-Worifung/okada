"""Public HTTP routes for regions — the list shown at rider signup."""
from __future__ import annotations

from fastapi import APIRouter

from app.core.security import CurrentUserId
from app.modules.regions.deps import RegionServiceDep
from app.modules.regions.schemas import RegionRead

router = APIRouter(prefix="/regions", tags=["regions"])


@router.get("", response_model=list[RegionRead])
async def list_regions(
    _user_id: CurrentUserId, service: RegionServiceDep
) -> list[RegionRead]:
    """Active service areas a rider can sign up to, each with its rider cap and
    how full it is (so a full region can be shown as unavailable)."""
    return await service.list_regions(active_only=True)
