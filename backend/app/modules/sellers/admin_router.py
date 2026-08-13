"""Admin-console routes over sellers and their stores (X-Admin-Key)."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.deps import PaginationDep
from app.core.security import DbSession
from app.modules.sellers.admin_schemas import (
    AdminEmailChange,
    AdminSellerDetail,
    AdminSellerPage,
    AdminSellerRow,
)
from app.modules.sellers.admin_service import AdminSellerService
from app.modules.verification.deps import AdminGuard


def get_admin_seller_service(session: DbSession) -> AdminSellerService:
    return AdminSellerService(session)


AdminSellerServiceDep = Annotated[
    AdminSellerService, Depends(get_admin_seller_service)
]

admin_router = APIRouter(
    prefix="/admin/sellers", tags=["sellers-admin"], dependencies=[AdminGuard]
)


@admin_router.get("", response_model=AdminSellerPage)
async def list_sellers(
    service: AdminSellerServiceDep,
    pagination: PaginationDep,
    query: str | None = None,
) -> AdminSellerPage:
    return await service.list_sellers(
        query=query, limit=pagination.limit, offset=pagination.offset
    )


@admin_router.get("/{seller_id}", response_model=AdminSellerDetail)
async def get_seller(
    seller_id: uuid.UUID, service: AdminSellerServiceDep
) -> AdminSellerDetail:
    return await service.get_seller(seller_id)


@admin_router.post("/{seller_id}/email", response_model=AdminSellerRow)
async def change_seller_email(
    seller_id: uuid.UUID,
    payload: AdminEmailChange,
    service: AdminSellerServiceDep,
) -> AdminSellerRow:
    return await service.change_email(seller_id, payload)


@admin_router.post("/{seller_id}/suspend", response_model=AdminSellerRow)
async def suspend_seller(
    seller_id: uuid.UUID, service: AdminSellerServiceDep
) -> AdminSellerRow:
    return await service.set_seller_suspended(seller_id, True)


@admin_router.post("/{seller_id}/unsuspend", response_model=AdminSellerRow)
async def unsuspend_seller(
    seller_id: uuid.UUID, service: AdminSellerServiceDep
) -> AdminSellerRow:
    return await service.set_seller_suspended(seller_id, False)


@admin_router.post("/{seller_id}/store/suspend", response_model=AdminSellerRow)
async def suspend_store(
    seller_id: uuid.UUID, service: AdminSellerServiceDep
) -> AdminSellerRow:
    return await service.set_store_suspended(seller_id, True)


@admin_router.post("/{seller_id}/store/unsuspend", response_model=AdminSellerRow)
async def unsuspend_store(
    seller_id: uuid.UUID, service: AdminSellerServiceDep
) -> AdminSellerRow:
    return await service.set_store_suspended(seller_id, False)
