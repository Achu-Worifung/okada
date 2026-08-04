"""Sender-facing HTTP routes for rider disputes.

The operator side (list / triage / resolve) lives in the admin console
(:mod:`app.modules.admin.router`), reusing :class:`DisputeService`.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, status

from app.core.deps import PaginationDep
from app.core.security import CurrentUserId
from app.modules.disputes.deps import DisputeServiceDep
from app.modules.disputes.schemas import DisputeCreate, DisputeRead

router = APIRouter(prefix="/disputes", tags=["disputes"])


@router.post("", response_model=DisputeRead, status_code=status.HTTP_201_CREATED)
async def open_dispute(
    payload: DisputeCreate,
    user_id: CurrentUserId,
    service: DisputeServiceDep,
) -> DisputeRead:
    """Open a dispute about the rider on one of your deliveries.

    Rejected if the delivery isn't yours, never had a rider, or you've already
    disputed it. An operator reviews it from the admin console and can resolve,
    dismiss, or ban the rider.
    """
    dispute = await service.open(user_id, payload)
    return DisputeRead.model_validate(dispute)


@router.get("", response_model=list[DisputeRead])
async def list_disputes(
    user_id: CurrentUserId,
    service: DisputeServiceDep,
    pagination: PaginationDep,
) -> list[DisputeRead]:
    """Your disputes, newest first, with their current review status."""
    disputes = await service.list_for_sender(
        user_id, limit=pagination.limit, offset=pagination.offset
    )
    return [DisputeRead.model_validate(d) for d in disputes]


@router.get("/{dispute_id}", response_model=DisputeRead)
async def get_dispute(
    dispute_id: uuid.UUID,
    user_id: CurrentUserId,
    service: DisputeServiceDep,
) -> DisputeRead:
    dispute = await service.get_for_sender(dispute_id, user_id)
    return DisputeRead.model_validate(dispute)
