"""Business logic for users."""
from __future__ import annotations

import uuid

from app.core.exceptions import NotFoundError
from app.modules.enums import UserRole
from app.modules.users.models import User
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import UserUpdate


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

    async def delete(self, user_id: uuid.UUID) -> None:
        user = await self.get(user_id)
        await self._repository.delete(user)
