"""HTTP routes for registering device push tokens."""
from __future__ import annotations

from fastapi import APIRouter

from app.core.security import CurrentUserId, DbSession
from app.modules.notifications.repository import DeviceTokenRepository
from app.modules.notifications.schemas import DeviceRegister

router = APIRouter(prefix="/devices", tags=["notifications"])


@router.post("/register", status_code=204)
async def register_device(
    payload: DeviceRegister, user_id: CurrentUserId, session: DbSession
) -> None:
    """Register (or re-home) an FCM token for the authenticated user's device."""
    await DeviceTokenRepository(session).upsert(user_id, payload.token, payload.platform)
