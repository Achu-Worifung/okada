"""Admin-authored broadcast notifications.

Lets an operator push an arbitrary title/body to a chosen audience — everyone,
all senders, all riders, or the riders of one region. Every recipient gets an
in-app inbox entry (works with no FCM configured); a push is fired on top when
Firebase is wired, best-effort.
"""
from __future__ import annotations

import uuid
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ValidationError
from app.modules.enums import UserRole
from app.modules.notifications.fcm import FirebaseSender
from app.modules.notifications.models import Announcement, Notification
from app.modules.notifications.repository import DeviceTokenRepository
from app.modules.riders.models import Rider
from app.modules.users.models import User


class AnnouncementTarget(StrEnum):
    ALL = "all"
    SENDERS = "senders"
    RIDERS = "riders"
    REGION = "region"


class AnnouncementService:
    def __init__(self, session: AsyncSession, sender: FirebaseSender) -> None:
        self._session = session
        self._tokens = DeviceTokenRepository(session)
        self._sender = sender

    async def _recipients(
        self, target: AnnouncementTarget, region_id: uuid.UUID | None
    ) -> list[uuid.UUID]:
        if target is AnnouncementTarget.REGION:
            if region_id is None:
                raise ValidationError("region_id is required to target a region.")
            stmt = select(Rider.user_id).where(Rider.region_id == region_id)
        elif target is AnnouncementTarget.SENDERS:
            stmt = select(User.id).where(User.role == UserRole.SENDER)
        elif target is AnnouncementTarget.RIDERS:
            stmt = select(User.id).where(User.role == UserRole.RIDER)
        else:  # ALL
            stmt = select(User.id)
        result = await self._session.execute(stmt)
        return [row[0] for row in result.all()]

    async def audience_size(
        self, target: AnnouncementTarget, region_id: uuid.UUID | None
    ) -> int:
        """How many people this target would reach, without sending anything."""
        return len(await self._recipients(target, region_id))

    async def find_by_key(self, idempotency_key: str) -> Announcement | None:
        result = await self._session.execute(
            select(Announcement).where(
                Announcement.idempotency_key == idempotency_key
            )
        )
        return result.scalar_one_or_none()

    async def recent(self, *, limit: int) -> list[Announcement]:
        """The broadcast log, newest first."""
        result = await self._session.execute(
            select(Announcement)
            .order_by(Announcement.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def broadcast(
        self,
        *,
        title: str,
        body: str,
        target: AnnouncementTarget,
        region_id: uuid.UUID | None = None,
        idempotency_key: str | None = None,
    ) -> Announcement:
        """Deliver an announcement to the target audience and log it.

        Replaying a key that already sent returns the original record without
        fanning out a second time — a broadcast can't be recalled, so a retry
        after a lost response must not double-push.
        """
        if idempotency_key is not None:
            existing = await self.find_by_key(idempotency_key)
            if existing is not None:
                return existing

        user_ids = await self._recipients(target, region_id)
        if user_ids:
            self._session.add_all(
                Notification(
                    user_id=uid,
                    type="announcement",
                    title=title[:120],
                    body=body[:255],
                )
                for uid in user_ids
            )
            await self._session.flush()
            # Push is a bonus on top of the inbox — never let it fail the write.
            if self._sender.enabled:
                tokens = await self._tokens.tokens_for_users(user_ids)
                await self._sender.send(
                    tokens,
                    title=title,
                    body=body,
                    data={"type": "announcement", "channel": "announcements"},
                    android_channel_id="announcements",
                )

        record = Announcement(
            title=title[:120],
            body=body[:255],
            target=str(target),
            region_id=region_id,
            recipient_count=len(user_ids),
            idempotency_key=idempotency_key,
        )
        self._session.add(record)
        await self._session.flush()
        return record
