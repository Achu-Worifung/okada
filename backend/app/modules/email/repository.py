"""Data access for email-verification tokens."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import delete, select

from app.core.repository import BaseRepository
from app.modules.email.models import EmailVerification
from app.modules.enums import EmailAudience


class EmailVerificationRepository(BaseRepository[EmailVerification]):
    model = EmailVerification

    async def get_by_token_hash(self, token_hash: str) -> EmailVerification | None:
        result = await self.session.execute(
            select(EmailVerification).where(
                EmailVerification.token_hash == token_hash
            )
        )
        return result.scalar_one_or_none()

    async def latest_for_account(
        self, audience: EmailAudience, account_id: uuid.UUID
    ) -> EmailVerification | None:
        """The most recently issued token for this account, spent or not.

        The resend cooldown reads it: how long ago we last mailed this person is
        a property of the last token, not of the account.
        """
        result = await self.session.execute(
            select(EmailVerification)
            .where(
                EmailVerification.audience == audience,
                EmailVerification.account_id == account_id,
            )
            .order_by(EmailVerification.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def invalidate_outstanding(
        self, audience: EmailAudience, account_id: uuid.UUID, *, now: datetime
    ) -> None:
        """Spend every unused token this account still has.

        Issuing a new link retires the old ones: two live links for one address
        means a forwarded mail from last week still works after the owner has
        asked for a fresh one, which is the whole reason to re-send.
        """
        result = await self.session.execute(
            select(EmailVerification).where(
                EmailVerification.audience == audience,
                EmailVerification.account_id == account_id,
                EmailVerification.consumed_at.is_(None),
            )
        )
        for token in result.scalars():
            token.consumed_at = now
        await self.session.flush()

    async def purge_expired(self, *, before: datetime) -> int:
        """Drop tokens that expired before ``before``. Housekeeping only — an
        expired row is already refused on its own merits."""
        result = await self.session.execute(
            delete(EmailVerification).where(EmailVerification.expires_at < before)
        )
        await self.session.flush()
        return result.rowcount or 0
