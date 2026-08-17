"""Pre-launch waitlist orchestration."""
from __future__ import annotations

from sqlalchemy.exc import IntegrityError

from app.modules.waitlist.models import WaitlistEntry
from app.modules.waitlist.repository import WaitlistRepository
from app.modules.waitlist.schemas import WaitlistJoin, WaitlistJoinRead


class WaitlistService:
    def __init__(self, *, entries: WaitlistRepository) -> None:
        self._entries = entries

    async def join(self, payload: WaitlistJoin) -> WaitlistJoinRead:
        """Reserve a spot, or update the one this address already holds.

        Signing up again is never rejected. Somebody who came back to change
        buyer to seller, or to fix a mistyped surname, should see it work — so a
        second submission overwrites the details and keeps the original place in
        the queue, which is the part they actually care about.
        """
        existing = await self._entries.get_by_email(payload.email)
        if existing is not None:
            return await self._refresh(existing, payload)

        entry = WaitlistEntry(
            email=payload.email,
            role=payload.role,
            first_name=payload.first_name,
            last_name=payload.last_name,
            phone=payload.phone,
            source=payload.source,
            location=payload.location,
            categories=list(payload.categories),
        )
        session = self._entries.session
        try:
            # A savepoint, so losing the race on the unique email costs this
            # INSERT and not the whole request's transaction.
            async with session.begin_nested():
                self._entries.add(entry)
                await session.flush()
        except IntegrityError:
            # Two submissions for one address, in flight at the same time. The
            # other one won; treat this as the repeat signup it turned out to be.
            existing = await self._entries.get_by_email(payload.email)
            if existing is None:  # pragma: no cover - the row must exist now
                raise
            return await self._refresh(existing, payload)

        return WaitlistJoinRead(
            status="joined",
            role=entry.role,
            position=await self._entries.position_of(entry),
        )

    async def _refresh(
        self, entry: WaitlistEntry, payload: WaitlistJoin
    ) -> WaitlistJoinRead:
        """Apply a repeat signup's details to the row it already has."""
        entry.role = payload.role
        entry.first_name = payload.first_name
        entry.last_name = payload.last_name
        # Only overwrite the number if one was given: clearing a phone we
        # already have because someone left the optional field blank on their
        # second visit would lose a contact for no reason.
        if payload.phone is not None:
            entry.phone = payload.phone
        if payload.location is not None:
            entry.location = payload.location
        # Categories track the role, so they are always rewritten: the schema
        # has already emptied them for a buyer or rider, which is exactly what
        # should happen when someone switches away from selling. Reassign the
        # whole list — a JSON column will not notice an in-place edit.
        entry.categories = list(payload.categories)
        await self._entries.session.flush()
        return WaitlistJoinRead(
            status="already_on_list",
            role=entry.role,
            position=await self._entries.position_of(entry),
        )
