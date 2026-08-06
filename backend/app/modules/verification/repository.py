"""Data access for rider verification documents."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import or_, select

from app.core.repository import BaseRepository
from app.modules.enums import DocumentStatus, DocumentType
from app.modules.verification.models import RiderDocument


class RiderDocumentRepository(BaseRepository[RiderDocument]):
    model = RiderDocument

    async def list_for_user(self, user_id: uuid.UUID) -> list[RiderDocument]:
        result = await self.session.execute(
            select(RiderDocument)
            .where(RiderDocument.user_id == user_id)
            .order_by(RiderDocument.created_at)
        )
        return list(result.scalars().all())

    async def get_for_user(
        self, user_id: uuid.UUID, doc_type: DocumentType
    ) -> RiderDocument | None:
        result = await self.session.execute(
            select(RiderDocument).where(
                RiderDocument.user_id == user_id,
                RiderDocument.type == doc_type,
            )
        )
        return result.scalar_one_or_none()

    async def get_owned(
        self, document_id: uuid.UUID, user_id: uuid.UUID
    ) -> RiderDocument | None:
        result = await self.session.execute(
            select(RiderDocument).where(
                RiderDocument.id == document_id,
                RiderDocument.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def due_for_expiry_reminder(
        self,
        *,
        window_end: datetime,
        remind_again_before: datetime,
        limit: int = 500,
    ) -> list[RiderDocument]:
        """Approved documents whose expiry falls on or before ``window_end``
        (including already-expired ones) that we either haven't reminded about
        or last reminded before ``remind_again_before`` — the reminder cooldown.
        Only approved documents matter: a rejected/pending one isn't the rider's
        active credential."""
        result = await self.session.execute(
            select(RiderDocument)
            .where(
                RiderDocument.status == DocumentStatus.APPROVED,
                RiderDocument.expires_at.is_not(None),
                RiderDocument.expires_at <= window_end,
                or_(
                    RiderDocument.expiry_reminded_at.is_(None),
                    RiderDocument.expiry_reminded_at <= remind_again_before,
                ),
            )
            .order_by(RiderDocument.expires_at)
            .limit(limit)
        )
        return list(result.scalars().all())
