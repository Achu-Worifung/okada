"""Rider business logic (stub).

Enough to register a rider profile and toggle availability so the rider flow
(screens 13–16) can be built out in a later iteration without schema churn.
"""
from __future__ import annotations

import uuid

from app.modules.riders.models import Rider
from app.modules.riders.repository import RiderRepository
from app.modules.riders.schemas import RiderOnlineUpdate


class RiderService:
    def __init__(self, repository: RiderRepository) -> None:
        self._repository = repository

    async def get_or_create(self, user_id: uuid.UUID) -> Rider:
        rider = await self._repository.get_by_user(user_id)
        if rider is None:
            rider = await self._repository.add(Rider(user_id=user_id))
        return rider

    async def set_online(self, user_id: uuid.UUID, payload: RiderOnlineUpdate) -> Rider:
        rider = await self.get_or_create(user_id)
        rider.is_online = payload.is_online
        if payload.current_lat is not None:
            rider.current_lat = payload.current_lat
        if payload.current_lng is not None:
            rider.current_lng = payload.current_lng
        return rider
