"""Business logic for users."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.core.exceptions import NotFoundError, ValidationError
from app.modules.enums import UserRole
from app.modules.users.models import User
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import UserUpdate

# The walkthroughs a client can dismiss, mapped to the User column they set.
_WALKTHROUGH_FLAGS = {
    "sender_send": "sender_walkthrough_seen",
    "rider_cashout": "rider_cashout_walkthrough_seen",
}


class UserService:
    def __init__(self, repository: UserRepository) -> None:
        self._repository = repository

    async def get_or_create_by_phone(self, phone: str) -> User:
        """Return the user for ``phone``, creating a sender account if new."""
        user = await self._repository.get_by_phone(phone)
        if user is None:
            user = User(phone=phone, role=UserRole.SENDER)
            user = await self._repository.add(user)
        return user

    async def get(self, user_id: uuid.UUID) -> User:
        user = await self._repository.get(user_id)
        if user is None:
            raise NotFoundError("User not found.")
        return user

    async def update(self, user_id: uuid.UUID, payload: UserUpdate) -> User:
        user = await self.get(user_id)
        if payload.name is not None:
            user.name = payload.name
            user.avatar_initial = payload.name.strip()[:1].upper() or None
        if payload.role is not None:
            user.role = payload.role
        return user

    async def mark_walkthrough_seen(self, user_id: uuid.UUID, key: str) -> User:
        """Record that a first-run walkthrough was dismissed (idempotent)."""
        column = _WALKTHROUGH_FLAGS.get(key)
        if column is None:
            raise ValidationError(
                "Unknown walkthrough.",
                details={"walkthrough": key, "known": sorted(_WALKTHROUGH_FLAGS)},
            )
        user = await self.get(user_id)
        setattr(user, column, True)
        return user

    async def accept_terms(self, user_id: uuid.UUID, version: str) -> User:
        """Record that the user accepted a given version of the terms, stamped
        with the time. Idempotent per version — re-accepting the same version
        simply refreshes the timestamp."""
        user = await self.get(user_id)
        user.terms_accepted_version = version
        user.terms_accepted_at = datetime.now(UTC)
        return user

    async def delete(self, user_id: uuid.UUID) -> None:
        user = await self.get(user_id)
        await self._repository.delete(user)
