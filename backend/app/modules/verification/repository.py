"""Data access for rider verification documents."""
from __future__ import annotations

import uuid

from sqlalchemy import select

from app.core.repository import BaseRepository
from app.modules.enums import DocumentType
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
