"""HTTP routes for the admin console — the operations dashboard.

Every route is guarded by the shared ``X-Admin-Key`` secret (:data:`AdminGuard`).
Document *review* and file serving delegate to the verification module so the
console reuses that single source of truth rather than re-implementing it.
"""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import Response

from app.core.deps import PaginationDep
from app.modules.admin.deps import AdminServiceDep
from app.modules.admin.schemas import (
    AdminDeliveryDetail,
    AdminDeliveryPage,
    AdminDriverDocument,
    AdminDriverPage,
    AdminDriverRead,
    AdminOverview,
    DocumentReviewRequest,
)
from app.modules.enums import DeliveryStatus
from app.modules.verification.deps import AdminGuard, VerificationServiceDep
from app.modules.verification.router import _sniff_media_type

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[AdminGuard])


@router.get("/overview", response_model=AdminOverview)
async def overview(service: AdminServiceDep) -> AdminOverview:
    """Headline platform metrics for the dashboard landing view."""
    return await service.overview()


# --- Live orders ----------------------------------------------------------


@router.get("/deliveries", response_model=AdminDeliveryPage)
async def list_deliveries(
    service: AdminServiceDep,
    pagination: PaginationDep,
    status: Annotated[DeliveryStatus | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=120)] = None,
) -> AdminDeliveryPage:
    """Every order on the platform, newest first — filter by status or search
    across addresses, recipient and the two parties' names/phones."""
    return await service.list_deliveries(
        status=status, query=q, limit=pagination.limit, offset=pagination.offset
    )


@router.get("/deliveries/{delivery_id}", response_model=AdminDeliveryDetail)
async def get_delivery(
    delivery_id: uuid.UUID, service: AdminServiceDep
) -> AdminDeliveryDetail:
    """One order opened up: fare breakdown, parties and its status timeline."""
    return await service.get_delivery(delivery_id)


# --- Drivers --------------------------------------------------------------


@router.get("/drivers", response_model=AdminDriverPage)
async def list_drivers(
    service: AdminServiceDep,
    pagination: PaginationDep,
    q: Annotated[str | None, Query(max_length=120)] = None,
) -> AdminDriverPage:
    """The driver roster with each one's verification state, documents,
    online status and lifetime earnings."""
    return await service.list_drivers(
        query=q, limit=pagination.limit, offset=pagination.offset
    )


@router.get("/drivers/{user_id}", response_model=AdminDriverRead)
async def get_driver(user_id: uuid.UUID, service: AdminServiceDep) -> AdminDriverRead:
    return await service.get_driver(user_id)


@router.post(
    "/drivers/documents/{document_id}/review", response_model=AdminDriverDocument
)
async def review_document(
    document_id: uuid.UUID,
    payload: DocumentReviewRequest,
    verification: VerificationServiceDep,
) -> AdminDriverDocument:
    """Approve or reject one of a driver's submitted documents."""
    document = await verification.review(document_id, payload.status, payload.note)
    return AdminDriverDocument.model_validate(document)


@router.get("/drivers/documents/{document_id}/file")
async def download_document(
    document_id: uuid.UUID, verification: VerificationServiceDep
) -> Response:
    """Serve a driver's document image/PDF for review."""
    data = await verification.load_file(document_id, user_id=None)
    return Response(content=data, media_type=_sniff_media_type(data))
