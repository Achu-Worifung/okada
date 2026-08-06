"""Dependencies for the disputes module."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.core.security import DbSession
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.disputes.repository import DisputeRepository
from app.modules.disputes.service import DisputeService


def get_dispute_service(session: DbSession) -> DisputeService:
    return DisputeService(DisputeRepository(session), DeliveryRepository(session))


DisputeServiceDep = Annotated[DisputeService, Depends(get_dispute_service)]
