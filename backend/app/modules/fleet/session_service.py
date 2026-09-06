"""Issuing, resolving and ending console sessions."""
from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenancy import bind_tenant
from app.modules.fleet.models import FleetSession, FleetUser
from app.modules.fleet.sessions import (
    generate_session_token,
    hash_session_token,
    tenant_from_token,
)

#: How long a console session lives without being renewed. Short next to the
#: thirty-day JWT this replaced: a dispatcher signs in at the start of a shift,
#: and a laptop left in a taxi stops being useful the same week.
SESSION_TTL = timedelta(days=7)

#: A signed-in browser is not asked to re-authenticate mid-shift, so activity
#: extends the session — but only once every few minutes, because writing a
#: timestamp on every request turns a read-heavy console into a write-heavy one.
TOUCH_INTERVAL = timedelta(minutes=5)


def hash_ip(ip: str | None) -> str | None:
    """A stable fingerprint of an address, never the address.

    Enough to tell a person "this session is from somewhere else"; not enough to
    reconstruct where anybody was.
    """
    return hashlib.sha256(ip.encode()).hexdigest() if ip else None


class FleetSessionService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def issue(
        self,
        user: FleetUser,
        *,
        user_agent: str | None = None,
        ip: str | None = None,
    ) -> str:
        """Start a session and return the raw token — the only time it exists."""
        now = datetime.now(UTC)
        raw, prefix = generate_session_token(user.tenant_id)
        self._session.add(
            FleetSession(
                tenant_id=user.tenant_id,
                fleet_user_id=user.id,
                token_hash=hash_session_token(raw),
                token_prefix=prefix,
                expires_at=now + SESSION_TTL,
                last_seen_at=now,
                user_agent=(user_agent or "")[:255] or None,
                ip_hash=hash_ip(ip),
            )
        )
        await self._session.flush()
        return raw

    async def resolve(self, raw: str) -> FleetSession | None:
        """The live session a token names, or None.

        Binds the tenant from the token *before* querying, which is what lets
        this table sit behind a row-level-security policy like every other one:
        the lookup is already scoped by the time it runs. A token naming a fleet
        the session is not in simply matches nothing — the tenant segment
        narrows the search, it never widens it.
        """
        tenant_id = tenant_from_token(raw)
        if tenant_id is None:
            return None
        bind_tenant(tenant_id)

        found = await self._session.execute(
            select(FleetSession).where(
                FleetSession.token_hash == hash_session_token(raw)
            )
        )
        record = found.scalar_one_or_none()
        if record is None:
            return None

        now = datetime.now(UTC)
        if not record.is_live(now):
            return None
        # Sliding expiry, written sparingly — see TOUCH_INTERVAL.
        last_seen = record.last_seen_at
        if last_seen is not None and last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=UTC)
        if last_seen is None or now - last_seen > TOUCH_INTERVAL:
            record.last_seen_at = now
            record.expires_at = now + SESSION_TTL
        return record

    async def revoke(self, record: FleetSession) -> None:
        """End one session. Effective on its next request, not on expiry."""
        record.revoked_at = datetime.now(UTC)

    async def revoke_all_for_user(self, fleet_user_id: uuid.UUID) -> int:
        """End every session a person holds.

        What a password change and a removal from the fleet both need. Doing it
        by expiry instead would leave a dismissed dispatcher signed in for a
        week, which is the failure this whole table exists to prevent.
        """
        now = datetime.now(UTC)
        found = await self._session.execute(
            select(FleetSession).where(
                FleetSession.fleet_user_id == fleet_user_id,
                FleetSession.revoked_at.is_(None),
            )
        )
        rows = list(found.scalars().all())
        for row in rows:
            row.revoked_at = now
        return len(rows)

    async def list_for_user(self, fleet_user_id: uuid.UUID) -> list[FleetSession]:
        """The sessions a person can see and end on the Team page."""
        now = datetime.now(UTC)
        found = await self._session.execute(
            select(FleetSession)
            .where(
                FleetSession.fleet_user_id == fleet_user_id,
                FleetSession.revoked_at.is_(None),
                FleetSession.expires_at > now,
            )
            .order_by(FleetSession.last_seen_at.desc())
        )
        return list(found.scalars().all())
