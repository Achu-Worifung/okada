"""HTTP routes for push-token registration and the notification inbox."""
from __future__ import annotations

from fastapi import APIRouter, Query

from app.core.security import CurrentUserId, DbSession
from app.modules.notifications.repository import (
    DeviceTokenRepository,
    NotificationRepository,
)
from app.modules.notifications.schemas import DeviceRegister, InboxRead

router = APIRouter(prefix="/devices", tags=["notifications"])

inbox_router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.post("/register", status_code=204)
async def register_device(
    payload: DeviceRegister, user_id: CurrentUserId, session: DbSession
) -> None:
    """Register (or re-home) an FCM token for the authenticated user's device."""
    await DeviceTokenRepository(session).upsert(user_id, payload.token, payload.platform)


@inbox_router.get("", response_model=InboxRead)
async def list_notifications(
    user_id: CurrentUserId,
    session: DbSession,
    limit: int = Query(default=50, ge=1, le=100),
) -> InboxRead:
    """The user's inbox, newest first, with the unread count for the badge."""
    repo = NotificationRepository(session)
    return InboxRead(
        items=await repo.list_for_user(user_id, limit=limit),  # type: ignore[arg-type]
        unread=await repo.unread_count(user_id),
    )


@inbox_router.post("/read", status_code=204)
async def mark_all_read(user_id: CurrentUserId, session: DbSession) -> None:
    """Marks every notification read — called when the inbox is opened."""
    await NotificationRepository(session).mark_all_read(user_id)
